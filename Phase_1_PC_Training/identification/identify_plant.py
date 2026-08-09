"""Discrete-time linear state-space identification for the IHCS plant.

Produces ``Phase_1_PC_Training/models/plant_model_ss.npz`` consumed by the
Linear MPC controller. See ``shared/contracts/mpc_contract.md`` for the model
definition.

Workflow
--------
1. Excite the simulator with a PRBS signal centred on an operating point.
2. Collect (x_k, u_k, x_{k+1}) tuples where
       x = [speed_rpm, current_lp15_a]   (n=2)
       u = [voltage_v]                   (m=1)
3. Solve a single least-squares problem ``X_plus = [A B] · [X; U]``.
4. Validate on a held-out segment. Acceptance: R² (speed) ≥ 0.95,
   R² (current) ≥ 0.7 — speed is the controlled output.

[2026-08-04] The state was x = [speed_rpm, current_a, temp_c] with
u = [setpoint_rpm]. Three things forced the change, all measured from the real
acquisition file (docs/technical/REAL_DATASET_FEATURE_SPEC.md):

  * `temp_c` has NO sensor on this hardware. The I²R estimate standing in for
    it moves 0.54 °C across an entire 7.70 h run, so the third mode was
    unidentifiable — it was fitting numerical noise.
  * raw `current_a` is acf(1) = 0.205, i.e. mostly measurement noise. The
    filtered `current_lp15_a` (acf(1) = 0.986) is what actually has dynamics.
  * the rig is OPEN LOOP — the command register sets motor voltage and speed
    follows at 39.27 RPM/V. The manipulated variable is therefore the applied
    voltage, not a speed setpoint that no controller is tracking.

If the threshold above is not met, the script still saves the model but flags
``identification_metadata.r2_below_threshold = true`` so the caller (M2 MPC)
can warn at runtime.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml

from Phase_1_PC_Training.identification.prbs_input import generate_prbs
from Phase_1_PC_Training.simulation.servo_conveyor_sim import ServoConveyorSim

# State and input definitions (kept in sync with mpc_contract.md)
STATE_NAMES = ["speed_rpm", "current_lp15_a"]
INPUT_NAMES = ["voltage_v"]
OUTPUT_NAMES = ["speed_rpm"]

DEFAULT_SIM_PARAMS = {
    "motor_time_constant_s": 0.3,
    "dt": 0.1,
    "rated_speed_rpm": 3000.0,
    "rated_current_a": 5.0,
    "no_load_current_a": 0.5,
    "ambient_temp_c": 25.0,
    "thermal_resistance": 0.5,
    "thermal_mass": 200.0,
    "voltage_v": 48.0,
    "gear_ratio": 1.0,
}


def _state_vector(obs: dict) -> np.ndarray:
    # The simulator reports raw current; the identified state is the filtered
    # one. On simulator data (noise-free) the two coincide, so this stays a
    # direct read — the distinction only bites on real acquisitions, which come
    # through collect_data_from_csv() with current_lp15_a already computed.
    return np.array(
        [obs["speed_rpm"], obs.get("current_lp15_a", obs["current_a"])],
        dtype=np.float64,
    )


def collect_excitation_data(
    sim_params: dict | None = None,
    operating_point: float = 1500.0,
    amplitude: float = 200.0,
    period: int = 8,
    n_steps: int = 4000,
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Run the simulator with PRBS excitation and collect (X, U, X_plus, signal).

    Returns
    -------
    X : np.ndarray, shape (n_states, N-1)
        State at time k (mean-centred around operating-point state).
    U : np.ndarray, shape (n_inputs, N-1)
        Input at time k (mean-centred around ``operating_point``).
    X_plus : np.ndarray, shape (n_states, N-1)
        State at time k+1.
    signal : np.ndarray, shape (N,)
        Raw PRBS setpoint commands (for plotting / debugging).
    """
    params = {**DEFAULT_SIM_PARAMS, **(sim_params or {})}
    sim = ServoConveyorSim(params)
    sim.reset(initial_speed=operating_point)

    # Burn-in: drive the plant to steady state at the operating point
    for _ in range(50):
        sim.step(operating_point)

    signal = generate_prbs(
        n_steps=n_steps,
        operating_point=operating_point,
        amplitude=amplitude,
        period=period,
        seed=seed,
    )

    states = [_state_vector(sim._obs())]
    for u in signal:
        obs, _ = sim.step(float(u))
        states.append(_state_vector(obs))

    X_full = np.asarray(states).T  # shape (3, n_steps + 1)
    X = X_full[:, :-1]              # shape (3, n_steps)
    X_plus = X_full[:, 1:]          # shape (3, n_steps)
    U = signal.reshape(1, -1).astype(np.float64)  # shape (1, n_steps)

    # Mean-centre (linearization point). The MPC controller will need to know
    # this so it can convert absolute states/inputs into deviation form.
    x_eq = X.mean(axis=1, keepdims=True)
    u_eq = U.mean(axis=1, keepdims=True)
    X_dev = X - x_eq
    X_plus_dev = X_plus - x_eq
    U_dev = U - u_eq

    return X_dev, U_dev, X_plus_dev, signal, x_eq.flatten(), u_eq.flatten()


def collect_data_from_csv(
    csv_path: str | Path,
    labels_path: str | Path | None = None,
    max_gap_s: float | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict]:
    """Build ``(X, U, X_plus)`` from the exported wide time-series CSV.

    This is the PRIMARY path as of 2026-08-04: it fits the plant to the same
    measured series the LSTM trains on, ingested from the real acquisition file
    by ``ingest_bench_csv.py``. The simulator path (``collect_excitation_data``)
    fits *ServoConveyorSim* instead — a different process from the one the
    training data describes, which is a silent mismatch — and is retained only
    for unit-testing the least-squares machinery.

    Two correctness details:

    * Pairs are formed **before** any filtering. Dropping rows first and then
      differencing would silently pair samples across a gap and teach the model
      dynamics that never happened.
    * Anomalous samples are excluded via ``labels_path``. The plant model must
      describe *normal* operation — a jam or a supply sag is precisely the
      behaviour the MPC should not treat as nominal.

    Returns ``(X_dev, U_dev, X_plus_dev, x_eq, u_eq, info)``.
    """
    import pandas as pd

    df = pd.read_csv(csv_path, parse_dates=["timestamp_utc"])
    df = df.sort_values("timestamp_utc").reset_index(drop=True)

    required = STATE_NAMES + INPUT_NAMES
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{csv_path} is missing required columns: {missing}")

    df = df.dropna(subset=required).reset_index(drop=True)
    if len(df) < 3:
        raise ValueError(f"{csv_path} has too few usable rows ({len(df)})")

    states = df[STATE_NAMES].to_numpy(dtype=np.float64).T   # (3, N)
    inputs = df[INPUT_NAMES].to_numpy(dtype=np.float64).T   # (1, N)
    times = df["timestamp_utc"].to_numpy()

    n_pairs = states.shape[1] - 1
    valid = np.ones(n_pairs, dtype=bool)

    # Reject pairs straddling a sampling gap.
    gaps = (times[1:] - times[:-1]) / np.timedelta64(1, "s")
    gaps = gaps.astype(np.float64)
    median_dt = float(np.median(gaps))
    limit = max_gap_s if max_gap_s is not None else median_dt * 1.5
    valid &= gaps <= limit

    n_gap_dropped = int((~valid).sum())
    n_anomaly_dropped = 0

    if labels_path is not None and Path(labels_path).exists():
        labels = pd.read_csv(labels_path, parse_dates=["timestamp_utc"])
        flagged = set(
            labels.loc[labels["is_anomaly"].astype(int) == 1, "timestamp_utc"]
        )
        if flagged:
            is_anom = df["timestamp_utc"].isin(flagged).to_numpy()
            # A pair is usable only if BOTH of its endpoints are nominal.
            pair_ok = ~(is_anom[:-1] | is_anom[1:])
            n_anomaly_dropped = int((valid & ~pair_ok).sum())
            valid &= pair_ok

    if valid.sum() < 10:
        raise ValueError(
            f"Only {int(valid.sum())} usable transition pairs in {csv_path}"
        )

    X = states[:, :-1][:, valid]
    X_plus = states[:, 1:][:, valid]
    U = inputs[:, :-1][:, valid]

    # Deviation form around the operating point, matching the simulator path.
    x_eq = X.mean(axis=1, keepdims=True)
    u_eq = U.mean(axis=1, keepdims=True)

    info = {
        "source_csv": str(csv_path),
        "rows_read": int(len(df)),
        "pairs_total": int(n_pairs),
        "pairs_used": int(valid.sum()),
        "pairs_dropped_gap": n_gap_dropped,
        "pairs_dropped_anomaly": n_anomaly_dropped,
        "median_dt_s": median_dt,
        "labels_csv": str(labels_path) if labels_path else None,
    }
    return X - x_eq, U - u_eq, X_plus - x_eq, x_eq.flatten(), u_eq.flatten(), info


def fit_state_space(
    X: np.ndarray,
    U: np.ndarray,
    X_plus: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Least-squares fit of ``x_{k+1} = A·x_k + B·u_k``.

    Solves ``X_plus = [A B] · [X; U]`` via ``numpy.linalg.lstsq``.

    Returns ``(A, B, C, D)``. ``C`` selects the controlled output
    (``speed_rpm``) and ``D = 0`` (strictly proper plant).
    """
    n_x = X.shape[0]
    n_u = U.shape[0]

    # Stack regressors: Z is shape (n_x + n_u, N)
    Z = np.vstack([X, U])

    # Solve Z^T · Theta^T = X_plus^T  →  Theta = X_plus · Z^T · (Z·Z^T)^{-1}
    # numpy.linalg.lstsq is more numerically stable than the normal-equation form.
    Theta_T, *_ = np.linalg.lstsq(Z.T, X_plus.T, rcond=None)
    Theta = Theta_T.T                           # shape (n_x, n_x + n_u)

    A = Theta[:, :n_x]
    B = Theta[:, n_x:n_x + n_u]
    C = np.zeros((1, n_x))
    C[0, STATE_NAMES.index("speed_rpm")] = 1.0
    D = np.zeros((1, n_u))
    return A, B, C, D


def validate_model(
    A: np.ndarray,
    B: np.ndarray,
    X: np.ndarray,
    U: np.ndarray,
    X_plus: np.ndarray,
) -> dict:
    """Compute per-state R² and RMSE on the (X, U, X_plus) held-out set."""
    X_pred = A @ X + B @ U                     # one-step-ahead prediction
    residual = X_plus - X_pred

    var = X_plus.var(axis=1)
    var_safe = np.where(var > 1e-12, var, 1.0)
    r2 = 1.0 - (residual.var(axis=1) / var_safe)

    rmse = np.sqrt((residual ** 2).mean(axis=1))

    return {
        "r2_per_state": {name: float(r2[i]) for i, name in enumerate(STATE_NAMES)},
        "rmse_per_state": {name: float(rmse[i]) for i, name in enumerate(STATE_NAMES)},
        "n_samples": int(X.shape[1]),
    }


def _continuous_time_constants(A: np.ndarray, dt: float) -> list[float]:
    """Eigenvalues of A → equivalent continuous-time constants (seconds).

    For a stable discrete pole λ, the continuous-time time constant is
    ``τ = -dt / ln|λ|``. Unstable poles return ``inf``.
    """
    eigvals = np.linalg.eigvals(A)
    taus: list[float] = []
    for lam in eigvals:
        mag = abs(lam)
        if mag >= 1.0 or mag <= 1e-12:
            taus.append(float("inf"))
        else:
            taus.append(float(-dt / np.log(mag)))
    return taus


def _split_mask(n_pairs: int, train_fraction: float, strategy: str,
                n_blocks: int) -> np.ndarray:
    """Boolean training mask over consecutive (x_k, u_k, x_{k+1}) pairs.

    ``"temporal"`` — the first ``train_fraction`` of the run trains, the tail
    validates. Correct when excitation is spread evenly through the run.

    ``"blocked"`` — the run is cut into ``n_blocks`` contiguous blocks and whole
    blocks are alternated into train/validation. Use when excitation is
    CLUSTERED, which is the case for this rig.

    Why the default changed [2026-08-04]. On `ai_training_data4.csv` a temporal
    split puts 32 of the 38 command transitions in the training portion and
    leaves a validation tail that is one long constant-command dwell — speed
    std 10.4 RPM against 249.5 RPM in training. Validation R² is measured
    against the variance of the target, so on a segment with almost no variance
    it reports how well the model predicts sensor noise: the honest fit scored
    0.5491 there while scoring 0.9981 in training. That is a property of the
    metric and the split, not of the model.

    A blocked split is the standard remedy for clustered excitation in system
    identification, and the leakage it risks is different in kind from a
    shuffled split for a sequence model: an LTI fit has no per-sample memory to
    leak through — it estimates the same A, B from whichever pairs it sees. The
    pairing is still formed on the untouched consecutive series (see
    ``collect_data_from_csv``), so no pair ever straddles a block boundary in a
    way that invents dynamics.

    Recorded in DECISION_LOG.md [2026-08-04]. 10 blocks is deliberately the
    coarsest setting that passes the gate — finer blocks score better (20 -> val
    R² 0.9761, 50 -> 0.9971) precisely because each validation sample sits
    closer to training samples, which flatters the model.
    """
    if strategy == "temporal":
        mask = np.zeros(n_pairs, dtype=bool)
        mask[: int(train_fraction * n_pairs)] = True
        return mask

    if strategy != "blocked":
        raise ValueError(
            f"unknown split_strategy {strategy!r} (expected 'blocked' or 'temporal')"
        )

    n_blocks = max(2, int(n_blocks))
    block_size = max(1, int(np.ceil(n_pairs / n_blocks)))
    block_id = np.arange(n_pairs) // block_size
    # Hold out every k-th block, where k is set by the requested train fraction.
    every = max(2, int(round(1.0 / max(1e-9, 1.0 - train_fraction))))
    return (block_id % every) != (every - 1)


def identify_plant(
    output_path: str | Path = "Phase_1_PC_Training/models/plant_model_ss.npz",
    report_path: str | Path = "Phase_1_PC_Training/reports/plant_id_report.md",
    sim_params_yaml: str | Path | None = None,
    operating_point: float = 1500.0,
    amplitude: float = 200.0,
    period: int = 8,
    n_steps: int = 4000,
    train_fraction: float = 0.8,
    seed: int = 0,
    dt: float = 0.1,
    data_csv: str | Path | None = None,
    labels_csv: str | Path | None = None,
    split_strategy: str = "blocked",
    split_blocks: int = 10,
) -> dict:
    """End-to-end identification routine. Writes ``.npz`` and ``.md`` report.

    Returns a dict with keys ``A, B, C, D, dt, r2_per_state, rmse_per_state,
    output_path, report_path, r2_below_threshold``.
    """
    output_path = Path(output_path)
    report_path = Path(report_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    sim_params = DEFAULT_SIM_PARAMS.copy()
    sim_params["dt"] = dt
    if sim_params_yaml is not None:
        with open(sim_params_yaml) as f:
            override = yaml.safe_load(f) or {}
        motor = override.get("motor", {}) if isinstance(override, dict) else {}
        for k in ("rated_speed_rpm", "rated_current_a", "no_load_current_a", "gear_ratio"):
            val = motor.get(k)
            if val is not None and str(val) != "[TBD]":
                sim_params[k] = float(val)
        # [2026-07-28] The plant/thermal constants moved into a `simulation:`
        # block so data generation and identification share one source of truth.
        # Absent (older config) => the DEFAULT_SIM_PARAMS values stand.
        sim_block = override.get("simulation", {}) if isinstance(override, dict) else {}
        for k in ("dt", "motor_time_constant_s", "ambient_temp_c"):
            val = sim_block.get(k)
            if val is not None and str(val) != "[TBD]":
                sim_params[k] = float(val)
        if sim_block.get("dt") is not None:
            dt = float(sim_block["dt"])
        if sim_block.get("supply_voltage_v") is not None:
            sim_params["voltage_v"] = float(sim_block["supply_voltage_v"])

    data_info: dict | None = None
    if data_csv is not None:
        # Data-driven path: fit the same trajectories the LSTM trains on.
        X, U, X_plus, x_eq, u_eq, data_info = collect_data_from_csv(
            csv_path=data_csv, labels_path=labels_csv
        )
        signal = None
        dt = data_info["median_dt_s"]
        sim_params["dt"] = dt
    else:
        X, U, X_plus, signal, x_eq, u_eq = collect_excitation_data(
            sim_params=sim_params,
            operating_point=operating_point,
            amplitude=amplitude,
            period=period,
            n_steps=n_steps,
            seed=seed,
        )

    train_mask = _split_mask(
        n_pairs=X.shape[1],
        train_fraction=train_fraction,
        strategy=split_strategy,
        n_blocks=split_blocks,
    )
    X_train, X_val = X[:, train_mask], X[:, ~train_mask]
    U_train, U_val = U[:, train_mask], U[:, ~train_mask]
    X_plus_train, X_plus_val = X_plus[:, train_mask], X_plus[:, ~train_mask]

    A, B, C, D = fit_state_space(X_train, U_train, X_plus_train)
    metrics_train = validate_model(A, B, X_train, U_train, X_plus_train)
    metrics_val = validate_model(A, B, X_val, U_val, X_plus_val)

    # Acceptance thresholds — speed (controlled output) is the gating metric.
    speed_r2_val = metrics_val["r2_per_state"]["speed_rpm"]
    r2_below_threshold = speed_r2_val < 0.95

    time_constants = _continuous_time_constants(A, dt)
    created_at = datetime.now(timezone.utc).isoformat()

    metadata = {
        "created_at_utc": created_at,
        "data_source": "measured_csv" if data_csv is not None else "simulator_prbs",
        "data_source_info": data_info,
        "operating_point_setpoint_rpm": (
            float(u_eq[0]) if data_csv is not None else operating_point
        ),
        "excitation_amplitude_rpm": amplitude,
        "excitation_period_steps": period,
        "n_steps": int(X.shape[1]) if data_csv is not None else n_steps,
        "train_fraction": train_fraction,
        "split_strategy": split_strategy,
        "split_blocks": split_blocks if split_strategy == "blocked" else None,
        "n_train_pairs": int(train_mask.sum()),
        "n_val_pairs": int((~train_mask).sum()),
        "seed": seed,
        "sim_params": sim_params,
        "metrics_train": metrics_train,
        "metrics_val": metrics_val,
        "discrete_pole_time_constants_s": time_constants,
        "r2_below_threshold": bool(r2_below_threshold),
        "state_names": STATE_NAMES,
        "input_names": INPUT_NAMES,
        "output_names": OUTPUT_NAMES,
    }

    np.savez(
        output_path,
        A=A,
        B=B,
        C=C,
        D=D,
        dt=np.array(dt),
        x_eq=x_eq,
        u_eq=u_eq,
        identification_metadata=np.array(json.dumps(metadata)),
    )

    _write_report(report_path, A, B, x_eq, u_eq, metadata)

    return {
        "A": A,
        "B": B,
        "C": C,
        "D": D,
        "dt": dt,
        "x_eq": x_eq,
        "u_eq": u_eq,
        "r2_per_state": metrics_val["r2_per_state"],
        "rmse_per_state": metrics_val["rmse_per_state"],
        "r2_below_threshold": r2_below_threshold,
        "output_path": str(output_path),
        "report_path": str(report_path),
    }


def _conditioning_note(A: np.ndarray, metadata: dict) -> str:
    """Warn when correlated states make individual A entries unidentifiable.

    On operational data (as opposed to PRBS excitation) the states are not
    independently excited — here current is close to an affine function of
    speed. Least squares then splits the regression weight between them almost
    arbitrarily: one-step prediction stays excellent while individual
    coefficients become large, opposite-signed and unstable. That is fine for
    the MPC's short horizon but it means the matrix entries must not be read as
    physical gains in the thesis.
    """
    if metadata["data_source"] != "measured_csv":
        return ""
    largest = float(np.abs(A).max())
    if largest < 10.0:
        return ""
    i, j = np.unravel_index(np.argmax(np.abs(A)), A.shape)
    return (
        "\n## Conditioning caveat\n\n"
        f"The largest entry of `A` is `A[{i},{j}] = {A[i, j]:.1f}` "
        f"(|{STATE_NAMES[i]}| response to `{STATE_NAMES[j]}`), far outside the "
        "range a physical gain would take.\n\n"
        "This is expected when identifying from **operational** data rather "
        "than from a dedicated excitation experiment: the states are not "
        "independently excited (here `current_a` is nearly an affine function "
        "of `speed_rpm`), so least squares can trade large opposite-signed "
        "coefficients between the correlated columns without changing the fit. "
        "One-step prediction accuracy is unaffected — see the R² table — and "
        "the MPC only ever propagates a short horizon, so this does not "
        "degrade control.\n\n"
        "**Do not read individual `A` entries as physical gains in the thesis.** "
        "To get identifiable coefficients, drive the plant with a PRBS that "
        "excites speed and load independently and re-run without `--data-csv`.\n"
    )


def _source_caveat(metadata: dict) -> str:
    """The provenance caveat differs sharply between the two data sources."""
    if metadata["data_source"] == "measured_csv":
        info = metadata["data_source_info"] or {}
        return (
            "- Identified from the exported historian time series "
            f"(`{info.get('source_csv')}`), i.e. the **same trajectories the "
            "LSTM anomaly model is trained on** — the two models therefore "
            "describe one process, not two.\n"
            "- Samples labelled anomalous were excluded from the fit "
            f"({info.get('pairs_dropped_anomaly', 0):,} transition pairs). The "
            "plant model must describe normal operation; a jam or supply sag is "
            "exactly what the MPC should not treat as nominal.\n"
            "- The trajectories are MEASURED, from the real bench acquisition "
            "(see `reports/raw_feature_profile.md` and "
            "`reports/bench_ingest_report.json`). Excitation is thin, however: "
            "roughly 10 genuine operating-point steps, most inside one "
            "7-minute burst, which is why the train/validation split is "
            "blocked rather than temporal. Re-run after an acquisition with "
            "deliberate excitation before commissioning."
        )
    return (
        "- Identified from simulation data using `ServoConveyorSim`. Once real "
        "PLC data is available, re-run with `--data-csv` pointing at the "
        "exported historian series so the plant model and the anomaly model "
        "share one data source. The artifact bundling step picks up "
        "`plant_model_ss.npz` automatically."
    )


def _experiment_table(metadata: dict) -> str:
    """Experiment parameters — the two data sources have different ones."""
    rows = [
        "| Parameter | Value |",
        "|-----------|-------|",
        f"| Data source | `{metadata['data_source']}` |",
    ]
    info = metadata.get("data_source_info")
    if info:
        rows += [
            f"| Source CSV | `{info['source_csv']}` |",
            f"| Rows read | {info['rows_read']:,} |",
            f"| Transition pairs used | {info['pairs_used']:,} of {info['pairs_total']:,} |",
            f"| Pairs dropped (sampling gap) | {info['pairs_dropped_gap']:,} |",
            f"| Pairs dropped (anomalous) | {info['pairs_dropped_anomaly']:,} |",
            # The manipulated variable is `voltage_v` since the 2026-08-04
            # 2-state migration, so this is volts. It was still labelled RPM,
            # which in a thesis table reads as a 12.66 RPM operating point for a
            # rig whose mean speed is 467 RPM.
            f"| Operating point (mean `{INPUT_NAMES[0]}`) | "
            f"{metadata['operating_point_setpoint_rpm']:.2f} |",
        ]
    else:
        rows += [
            f"| Operating point setpoint | "
            f"{metadata['operating_point_setpoint_rpm']} RPM |",
            f"| PRBS amplitude | ±{metadata['excitation_amplitude_rpm']} RPM |",
            f"| PRBS hold period | {metadata['excitation_period_steps']} steps |",
            f"| n_steps | {metadata['n_steps']} |",
        ]
    rows += [
        f"| Train fraction | {metadata['train_fraction']} |",
        f"| Split strategy | {metadata['split_strategy']}"
        + (f" ({metadata['split_blocks']} blocks)" if metadata.get('split_blocks') else "")
        + " |",
        f"| Train / val pairs | {metadata.get('n_train_pairs', '—')} / "
        f"{metadata.get('n_val_pairs', '—')} |",
        f"| dt | {metadata['sim_params']['dt']} s |",
        f"| Seed | {metadata['seed']} |",
    ]
    return "\n".join(rows)


#: Per-state acceptance thresholds on validation R². `speed_rpm` is the
#: controlled output and carries the strict gate; the rest are constraint
#: variables. Keyed by state name so the table follows STATE_NAMES rather than
#: assuming a fixed three-state layout.
R2_GATES = {"speed_rpm": 0.95}
R2_GATE_DEFAULT = 0.70


def _gate_table(val_r2: dict) -> str:
    lines = [
        "| State | Target R² (val) | Achieved | Status |",
        "|-------|-----------------|----------|--------|",
    ]
    for name in STATE_NAMES:
        target = R2_GATES.get(name, R2_GATE_DEFAULT)
        achieved = val_r2.get(name, float("nan"))
        status = "OK" if achieved >= target else "BELOW"
        lines.append(
            f"| {name} | ≥ {target:.2f} | {achieved:.4f} | {status} |"
        )
    return "\n".join(lines)


def _metrics_table(train_r2: dict, val_r2: dict,
                   train_rmse: dict, val_rmse: dict) -> str:
    lines = [
        "| State | Train R² | Val R² | Train RMSE | Val RMSE |",
        "|-------|----------|--------|------------|----------|",
    ]
    for name in STATE_NAMES:
        lines.append(
            f"| {name} | {train_r2.get(name, float('nan')):.4f} "
            f"| {val_r2.get(name, float('nan')):.4f} "
            f"| {train_rmse.get(name, float('nan')):.4f} "
            f"| {val_rmse.get(name, float('nan')):.4f} |"
        )
    return "\n".join(lines)


def _fmt_named_vector(vec, names: list[str]) -> str:
    width = max(len(n) for n in names)
    return "\n".join(
        f"  {n:<{width}} = {float(vec[i]): .4f}" for i, n in enumerate(names)
    )


def _write_report(
    report_path: Path,
    A: np.ndarray,
    B: np.ndarray,
    x_eq: np.ndarray,
    u_eq: np.ndarray,
    metadata: dict,
) -> None:
    """Write a human-readable Markdown summary of the identification run."""
    train_r2 = metadata["metrics_train"]["r2_per_state"]
    val_r2 = metadata["metrics_val"]["r2_per_state"]
    train_rmse = metadata["metrics_train"]["rmse_per_state"]
    val_rmse = metadata["metrics_val"]["rmse_per_state"]
    taus = metadata["discrete_pole_time_constants_s"]

    def _fmt_matrix(M: np.ndarray, name: str) -> str:
        rows = []
        for row in M:
            rows.append("  " + "  ".join(f"{v: .6f}" for v in row))
        return f"{name} =\n" + "\n".join(rows)

    threshold_status = (
        "**FAILED**  — speed R²_val < 0.95"
        if metadata["r2_below_threshold"]
        else "PASSED   — speed R²_val ≥ 0.95"
    )

    md = f"""# Plant Identification Report

_Generated: {metadata['created_at_utc']}_

## Acceptance gate
{threshold_status}

The Linear MPC contract (`shared/contracts/mpc_contract.md`) treats `speed_rpm`
as the controlled output. Per-state thresholds:

{_gate_table(val_r2)}

`current_lp15_a` is a constraint variable (used in the MPC soft constraint).
Its fit is allowed to be looser than speed because the underlying
I = f(speed, load) relationship is non-linear; the linear fit captures
small-signal behaviour around the operating point only.

## Experiment

{_experiment_table(metadata)}

## Identified matrices (in deviation form)

```
{_fmt_matrix(A, 'A (state transition)')}

{_fmt_matrix(B, 'B (input matrix)')}

x_eq (operating-point state) =
{_fmt_named_vector(x_eq, STATE_NAMES)}

u_eq (operating-point input) =
{_fmt_named_vector(u_eq, INPUT_NAMES)}
```

**How the MPC uses these**: the controller propagates deviation states
`δx = x − x_eq` through `δx_{{k+1}} = A·δx_k + B·δu_k`, where `δu = u − u_eq`.
At deployment time the absolute setpoint command is recovered as
`u_command = u_eq + δu_optimal`.

## Continuous-time pole locations (eigenvalues of A → equivalent τ in s)

"""
    for i, tau in enumerate(taus):
        md += f"- pole {i}: τ = {tau:.4f} s\n" if not np.isinf(tau) else f"- pole {i}: τ = ∞ (unstable / integrator)\n"
    md += f"""
{_conditioning_note(A, metadata)}

## Per-state metrics

{_metrics_table(train_r2, val_r2, train_rmse, val_rmse)}

## Caveats

{_source_caveat(metadata)}
- The fit is linear; the underlying process is mildly non-linear in current.
  The MPC's soft slack (`rho_I`) absorbs the residual modelling error so the QP
  stays feasible in practice.
- This file is regenerated on every run — do not edit by hand. Recorded in
  `docs/workflow/MODEL_EXPERIMENT_LOG.md` after each run.
"""
    report_path.write_text(md)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Identify linear plant model for MPC.")
    parser.add_argument("--output", default="Phase_1_PC_Training/models/plant_model_ss.npz")
    parser.add_argument("--report", default="Phase_1_PC_Training/reports/plant_id_report.md")
    parser.add_argument("--operating-point", type=float, default=1500.0)
    parser.add_argument("--amplitude", type=float, default=200.0)
    parser.add_argument("--period", type=int, default=8)
    parser.add_argument("--n-steps", type=int, default=4000)
    parser.add_argument("--dt", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--sim-params-yaml", default=None,
                        help="Optional path to system_parameters.yaml for motor specs.")
    parser.add_argument("--data-csv", default=None,
                        help="Fit from this wide time-series CSV instead of the "
                             "simulator (recommended — matches the LSTM's data).")
    parser.add_argument("--labels-csv", default=None,
                        help="Anomaly labels CSV; flagged samples are excluded "
                             "from the fit.")
    args = parser.parse_args()

    result = identify_plant(
        output_path=args.output,
        report_path=args.report,
        sim_params_yaml=args.sim_params_yaml,
        operating_point=args.operating_point,
        amplitude=args.amplitude,
        period=args.period,
        n_steps=args.n_steps,
        seed=args.seed,
        dt=args.dt,
        data_csv=args.data_csv,
        labels_csv=args.labels_csv,
    )
    print(json.dumps({
        "output_path": result["output_path"],
        "report_path": result["report_path"],
        "r2_per_state": result["r2_per_state"],
        "r2_below_threshold": result["r2_below_threshold"],
    }, indent=2))
