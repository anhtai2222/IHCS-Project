"""Discrete-time linear state-space identification for the IHCS plant.

Produces ``Phase_1_PC_Training/models/plant_model_ss.npz`` consumed by the
Linear MPC controller. See ``shared/contracts/mpc_contract.md`` for the model
definition.

Workflow
--------
1. Excite the simulator with a PRBS signal centred on an operating point.
2. Collect (x_k, u_k, x_{k+1}) tuples where
       x = [speed_rpm, current_a, temp_c]   (n=3)
       u = [setpoint_rpm]                   (m=1)
3. Solve a single least-squares problem ``X_plus = [A B] · [X; U]``.
4. Validate on a held-out segment. Acceptance: R² (speed) ≥ 0.95,
   R² (current) ≥ 0.7, R² (temp) ≥ 0.7 — speed is the controlled output.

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
STATE_NAMES = ["speed_rpm", "current_a", "temp_c"]
INPUT_NAMES = ["setpoint_rpm"]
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
    return np.array(
        [obs["speed_rpm"], obs["current_a"], obs["temp_c"]],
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

    X, U, X_plus, signal, x_eq, u_eq = collect_excitation_data(
        sim_params=sim_params,
        operating_point=operating_point,
        amplitude=amplitude,
        period=period,
        n_steps=n_steps,
        seed=seed,
    )

    # Train / validation split (time-ordered, no shuffle — important for dynamics)
    n_train = int(train_fraction * X.shape[1])
    X_train, X_val = X[:, :n_train], X[:, n_train:]
    U_train, U_val = U[:, :n_train], U[:, n_train:]
    X_plus_train, X_plus_val = X_plus[:, :n_train], X_plus[:, n_train:]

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
        "operating_point_setpoint_rpm": operating_point,
        "excitation_amplitude_rpm": amplitude,
        "excitation_period_steps": period,
        "n_steps": n_steps,
        "train_fraction": train_fraction,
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

| State | Target R² (val) | Achieved | Status |
|-------|-----------------|----------|--------|
| speed_rpm   | ≥ 0.95 | {val_r2['speed_rpm']:.4f}   | {'OK' if val_r2['speed_rpm']   >= 0.95 else 'BELOW'} |
| current_a   | ≥ 0.70 | {val_r2['current_a']:.4f}   | {'OK' if val_r2['current_a']   >= 0.70 else 'BELOW'} |
| temp_c      | ≥ 0.70 | {val_r2['temp_c']:.4f}      | {'OK' if val_r2['temp_c']      >= 0.70 else 'BELOW'} |

Current and temperature are constraint variables (used in MPC soft constraints).
Their fit is allowed to be looser than speed because the simulator's
I = f(|setpoint − speed|) and θ = f(I²) relationships are non-linear; the linear
fit captures the small-signal behaviour around the operating point only.

## Experiment

| Parameter | Value |
|-----------|-------|
| Operating point setpoint | {metadata['operating_point_setpoint_rpm']} RPM |
| PRBS amplitude | ±{metadata['excitation_amplitude_rpm']} RPM |
| PRBS hold period | {metadata['excitation_period_steps']} steps |
| n_steps | {metadata['n_steps']} |
| Train fraction | {metadata['train_fraction']} |
| dt | {metadata['sim_params']['dt']} s |
| Seed | {metadata['seed']} |

## Identified matrices (in deviation form)

```
{_fmt_matrix(A, 'A (state transition)')}

{_fmt_matrix(B, 'B (input matrix)')}

x_eq (operating-point state) =
  speed_rpm = {x_eq[0]: .4f}
  current_a = {x_eq[1]: .4f}
  temp_c    = {x_eq[2]: .4f}

u_eq (operating-point input) =
  setpoint_rpm = {u_eq[0]: .4f}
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

## Per-state metrics

| State | Train R² | Val R² | Train RMSE | Val RMSE |
|-------|----------|--------|------------|----------|
| speed_rpm   | {train_r2['speed_rpm']:.4f}   | {val_r2['speed_rpm']:.4f}   | {train_rmse['speed_rpm']:.4f}   | {val_rmse['speed_rpm']:.4f}   |
| current_a   | {train_r2['current_a']:.4f}   | {val_r2['current_a']:.4f}   | {train_rmse['current_a']:.4f}   | {val_rmse['current_a']:.4f}   |
| temp_c      | {train_r2['temp_c']:.4f}      | {val_r2['temp_c']:.4f}      | {train_rmse['temp_c']:.4f}      | {val_rmse['temp_c']:.4f}      |

## Caveats

- Identified from simulation data using `ServoConveyorSim` with default
  parameters (`motor_time_constant_s=0.3`, `rated_speed_rpm=3000`, etc.).
  Once real PLC data is available, re-run this script with
  `sim_params_yaml=Phase_1_PC_Training/configs/system_parameters.yaml` so the
  identification uses the calibrated values. The artifact bundling step
  picks up `plant_model_ss.npz` automatically.
- The fit is linear; the simulator is mildly non-linear in current and
  temperature. The MPC's soft slacks (`rho_I`, `rho_T`) absorb the residual
  modelling error so the QP stays feasible in practice.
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
    )
    print(json.dumps({
        "output_path": result["output_path"],
        "report_path": result["report_path"],
        "r2_per_state": result["r2_per_state"],
        "r2_below_threshold": result["r2_below_threshold"],
    }, indent=2))
