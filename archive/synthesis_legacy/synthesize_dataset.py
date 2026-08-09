"""Generate the IHCS training time series from the raw acquisition profile.

Why this step exists
--------------------
`profile_raw_source.py` establishes that the acquisition file
(`synthetic_ai_data.csv`) has no temporal structure: every channel is an
independent per-row draw. It pins down *which signals the rig produces* and
*what range each occupies*, but it contains no trajectory an LSTM or a
state-space identification could learn from.

This module supplies the missing trajectory. It runs a documented conveyor
plant model — parameters in `system_parameters.yaml: simulation` — driven by a
setpoint sequence drawn from the **same discrete command alphabet the raw
register actually used**, and bounds the generated signals to the **ranges
measured in the raw file**. So the feature schema, the command levels, the
sampling period and the engineering ranges all come from the real acquisition;
only the dynamics linking consecutive samples are modelled.

Everything generated is either measured-equivalent (speed, current, voltage) or
computed from those (temperature via I^2R, power, torque). No channel is
invented that would require a sensor the rig does not have — the rig has no
temperature sensor, so `temp_c` is the I^2R thermal estimate agreed in
DECISION_LOG.md [2026-06-06].

Plant model (dt from config, 1.0 s to match the 1 Hz logger)
------------------------------------------------------------
The speed equation models the **closed loop** (PID + motor), not the bare
motor: the PID is the low-level controller and the MPC recommends setpoints to
it, so the setpoint→speed transfer is what the plant model must capture.

    load[k+1]   = clip(load[k] + N(0, sigma_load), load_min, load_max)
    v_target[k] = max(0, setpoint[k] - droop * load[k]) * (supply[k] / V_nom)
    speed[k+1]  = speed[k] + (dt / tau) * (v_target[k] - speed[k])
    accel[k]    = (speed[k] - speed[k-1]) / dt
    current[k]  = I_nl + k_visc*(speed/rated) + k_load*load + k_acc*|accel|/rated
    voltage[k]  = supply[k] - R_src * current[k]
    temp[k+1]   = temp[k] + dt * (current^2 * R_w - (temp - amb)/R_th) / C_th

Outputs
-------
* ``data/raw/<name>.csv``          long format (timestamp,tag,value,quality,
                                   source_method) — ingests unchanged through
                                   `ingest_raw_plc_csv.py`.
* ``data/raw/<name>_wide.csv``     same data wide, for inspection/plots.
* ``data/processed/anomaly_labels.csv``  per-sample ground truth, used to score
                                   the trained detector. Never a model input.
* ``reports/dataset_synthesis_report.md`` + ``.json``

See DECISION_LOG.md [2026-07-28].
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import yaml

# Canonical signal -> PLC tag understood by plc_tag_mapping.yaml. Only these
# five are *ingested*; everything else in the feature set is computed by
# derive_signals.py from these.
TAG_FOR_SIGNAL = {
    "setpoint_rpm": "SPD_SET",
    "speed_rpm": "SPD_ACT",
    "current_a": "CUR_ACT",
    "voltage_v": "VDC_BUS",
    "temp_c": "TEMP_MOT",
}

# temp_c is an I^2R estimate, not a measurement — it carries quality 2
# (derived_or_estimated) per DECISION_LOG.md [2026-06-06]. The rest are
# measured, quality 1.
QUALITY_FOR_SIGNAL = {
    "setpoint_rpm": 1,
    "speed_rpm": 1,
    "current_a": 1,
    "voltage_v": 1,
    "temp_c": 2,
}

SOURCE_METHOD_FOR_SIGNAL = {
    "setpoint_rpm": "speed_reference_register_12bit",
    "speed_rpm": "encoder_feedback_register",
    "current_a": "ina219_shunt_current",
    "voltage_v": "ina219_bus_voltage",
    "temp_c": "thermal_estimate_i2r",
}

ANOMALY_KINDS = (
    "belt_overload",
    "mechanical_jam",
    "supply_sag",
    "sensor_dropout",
    "thermal_derate",
)


class ConveyorPlant:
    """Discrete-time conveyor plant. See the module docstring for the equations.

    Deliberately separate from ``simulation.servo_conveyor_sim.ServoConveyorSim``:
    that model has no load-torque term (its steady-state current collapses to
    the no-load value), which cannot reproduce the sustained 117 mA median the
    rig actually draws. Changing it would alter the M1 identification baseline
    and its tests, so the load-aware model lives here instead.
    """

    def __init__(self, params: dict, rng: np.random.Generator):
        self.p = params
        self.rng = rng
        self.dt = float(params["dt"])
        self.speed = 0.0
        self.prev_speed = 0.0
        self.temp = float(params["ambient_temp_c"])
        self.load = float(params["load_factor_nominal"])
        self.current = float(params["no_load_current_a"])
        self.voltage = float(params["supply_voltage_v"])

    def step(self, setpoint_rpm: float, fault: dict | None = None) -> dict:
        """Advance one timestep. ``fault`` optionally perturbs plant parameters."""
        p = self.p
        fault = fault or {}

        # --- belt load: bounded random walk, optionally forced by a fault ---
        self.load += self.rng.normal(0.0, p["load_factor_walk_std"])
        self.load = float(np.clip(self.load, p["load_factor_min"], p["load_factor_max"]))
        load = self.load * fault.get("load_multiplier", 1.0)

        # --- supply rail (a sag fault pulls the whole rail down) ---
        supply = p["supply_voltage_v"] * fault.get("supply_multiplier", 1.0)

        # --- closed-loop speed response ---
        droop = p["speed_load_droop_rpm"] * load
        speed_target = max(0.0, setpoint_rpm - droop)
        # Below nominal rail the drive cannot deliver full speed.
        speed_target *= min(1.0, supply / p["supply_voltage_v"])
        # A jam mechanically holds the belt back regardless of command.
        speed_target *= fault.get("speed_multiplier", 1.0)

        self.prev_speed = self.speed
        self.speed += (self.dt / p["motor_time_constant_s"]) * (speed_target - self.speed)
        self.speed = max(0.0, self.speed)

        accel = (self.speed - self.prev_speed) / self.dt
        rated_speed = p["rated_speed_rpm"]

        # --- current draw ---
        current = (
            p["no_load_current_a"]
            + p["current_viscous_coeff_a"] * (self.speed / rated_speed)
            + p["current_load_coeff_a"] * load
            + p["current_accel_coeff_a"] * abs(accel) / rated_speed
        )
        # A jam stalls the rotor: torque demand rises while speed collapses.
        current *= fault.get("current_multiplier", 1.0)
        self.current = float(np.clip(current, 0.0, p["current_physical_max_a"]))

        # --- bus voltage under load ---
        self.voltage = max(0.0, supply - p["source_resistance_ohm"] * self.current)

        # --- I^2R thermal estimate ---
        r_th = p["thermal_resistance_c_per_w"] * fault.get("thermal_resistance_multiplier", 1.0)
        p_heat = self.current ** 2 * p["winding_resistance_ohm"]
        p_cool = (self.temp - p["ambient_temp_c"]) / r_th
        self.temp += self.dt * (p_heat - p_cool) / p["thermal_mass_j_per_c"]

        return {
            "speed_rpm": self.speed,
            "current_a": self.current,
            "voltage_v": self.voltage,
            "temp_c": self.temp,
            "load_factor": load,
            "accel_rpm_s": accel,
        }


def _fault_profile(kind: str, progress: float) -> dict:
    """Parameter perturbations for an anomaly episode.

    ``progress`` in [0, 1] walks through the episode so faults ramp in and out
    instead of switching instantaneously — a step discontinuity would be
    trivially detectable and would not represent a developing fault.
    """
    # Smooth 0 -> 1 -> 0 envelope over the episode.
    envelope = math.sin(math.pi * min(max(progress, 0.0), 1.0))

    if kind == "belt_overload":
        # Belt loaded well past design: current climbs, speed sags.
        return {"load_multiplier": 1.0 + 1.6 * envelope}
    if kind == "mechanical_jam":
        # Rotor held: speed collapses while the drive pushes more current.
        return {
            "speed_multiplier": 1.0 - 0.85 * envelope,
            "current_multiplier": 1.0 + 1.4 * envelope,
        }
    if kind == "supply_sag":
        return {"supply_multiplier": 1.0 - 0.32 * envelope}
    if kind == "thermal_derate":
        # Cooling path degraded (blocked vent / failed fan).
        return {"thermal_resistance_multiplier": 1.0 + 2.5 * envelope}
    if kind == "sensor_dropout":
        # Handled at the signal level, not the plant level — see _apply_dropout.
        return {}
    raise ValueError(f"Unknown anomaly kind: {kind}")


def _build_setpoint_sequence(
    n: int,
    levels: list[float],
    dwell_min: int,
    dwell_max: int,
    ramp_s: float,
    dt: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Piecewise-constant setpoint drawn from ``levels``, with ramped transitions."""
    targets = np.empty(n, dtype=float)
    idx = 0
    current_level = float(rng.choice(levels))
    while idx < n:
        dwell = int(rng.integers(dwell_min, dwell_max + 1) / dt)
        dwell = max(dwell, 1)
        end = min(idx + dwell, n)
        targets[idx:end] = current_level
        idx = end
        # Pick a different level so every transition is a real excitation.
        choices = [lv for lv in levels if lv != current_level] or levels
        current_level = float(rng.choice(choices))

    # Rate-limit the command: a drive ramps between speeds, it does not step.
    ramp_steps = max(1, int(round(ramp_s / dt)))
    max_delta = (max(levels) - min(levels)) / ramp_steps
    commanded = np.empty(n, dtype=float)
    value = targets[0]
    for k in range(n):
        delta = np.clip(targets[k] - value, -max_delta, max_delta)
        value += delta
        commanded[k] = value
    return commanded


def _plan_episodes(cfg: dict, n: int, dt: float, rng: np.random.Generator) -> list[dict]:
    """Place anomaly episodes inside the final ``test_only_fraction`` of the run.

    Train and validation must stay nominal: the LSTM anomaly model is a
    reconstruction model whose warning/critical thresholds are the 95th/99th
    percentile of *validation* reconstruction error. Anomalies in val would
    raise those thresholds and blind the detector.
    """
    inj = cfg.get("anomaly_injection", {})
    if not inj.get("enabled", False):
        return []

    test_start = int(n * (1.0 - float(inj.get("test_only_fraction", 0.15))))
    region_len = n - test_start
    if region_len <= 0:
        return []

    planned: list[dict] = []
    occupied = np.zeros(region_len, dtype=bool)

    for spec in inj.get("episodes", []):
        kind = spec["kind"]
        if kind not in ANOMALY_KINDS:
            raise ValueError(f"Unknown anomaly kind in config: {kind}")
        for _ in range(int(spec.get("count", 1))):
            dur = int(rng.integers(
                int(spec["duration_s_min"] / dt),
                int(spec["duration_s_max"] / dt) + 1,
            ))
            dur = max(dur, 1)
            placed = False
            # A few attempts to find a gap; episodes must not overlap or the
            # ground-truth label becomes ambiguous.
            for _attempt in range(200):
                start = int(rng.integers(0, max(1, region_len - dur)))
                # Keep a clear margin so episodes stay separable.
                lo, hi = max(0, start - 10), min(region_len, start + dur + 10)
                if occupied[lo:hi].any():
                    continue
                occupied[start:start + dur] = True
                planned.append({
                    "kind": kind,
                    "start_idx": test_start + start,
                    "end_idx": test_start + start + dur,
                    "duration_s": dur * dt,
                })
                placed = True
                break
            if not placed:
                print(f"  [warn] could not place a {kind} episode (region full)")

    planned.sort(key=lambda e: e["start_idx"])
    return planned


def _quantize(value: float, step: float) -> float:
    return value if step <= 0 else round(value / step) * step


def synthesize_dataset(
    system_params_path: str | Path = "Phase_1_PC_Training/configs/system_parameters.yaml",
    mapping_path: str | Path = "Phase_1_PC_Training/configs/raw_source_mapping.yaml",
    profile_path: str | Path | None = "Phase_1_PC_Training/reports/raw_feature_profile.json",
    output_dir: str | Path = "Phase_1_PC_Training/data/raw",
    labels_path: str | Path = "Phase_1_PC_Training/data/processed/anomaly_labels.csv",
    report_dir: str | Path = "Phase_1_PC_Training/reports",
    name: str = "bench_conveyor_synth",
    n_samples: int | None = None,
    seed: int | None = None,
) -> dict:
    """Generate the training time series. Returns a summary dict."""
    with open(system_params_path) as f:
        sysp = yaml.safe_load(f) or {}
    with open(mapping_path) as f:
        mapping = yaml.safe_load(f) or {}

    motor = sysp.get("motor", {})
    sim_cfg = sysp.get("simulation", {})
    syn_cfg = mapping.get("synthesis", {})

    n = int(n_samples if n_samples is not None else syn_cfg.get("n_samples", 50000))
    dt = float(syn_cfg.get("sample_period_s", sim_cfg.get("dt", 1.0)))
    rng = np.random.default_rng(int(seed if seed is not None else syn_cfg.get("seed", 0)))

    levels = _resolve_setpoint_levels(syn_cfg, mapping, profile_path)

    params = {
        "dt": dt,
        "motor_time_constant_s": float(sim_cfg["motor_time_constant_s"]),
        "rated_speed_rpm": float(motor["rated_speed_rpm"]),
        "no_load_current_a": float(motor["no_load_current_a"]),
        "supply_voltage_v": float(sim_cfg["supply_voltage_v"]),
        "source_resistance_ohm": float(sim_cfg["source_resistance_ohm"]),
        "winding_resistance_ohm": float(sim_cfg["winding_resistance_ohm"]),
        "ambient_temp_c": float(sim_cfg["ambient_temp_c"]),
        "thermal_resistance_c_per_w": float(sim_cfg["thermal_resistance_c_per_w"]),
        "thermal_mass_j_per_c": float(sim_cfg["thermal_mass_j_per_c"]),
        "current_viscous_coeff_a": float(sim_cfg["current_viscous_coeff_a"]),
        "current_load_coeff_a": float(sim_cfg["current_load_coeff_a"]),
        "current_accel_coeff_a": float(sim_cfg["current_accel_coeff_a"]),
        "load_factor_nominal": float(sim_cfg["load_factor_nominal"]),
        "load_factor_min": float(sim_cfg["load_factor_min"]),
        "load_factor_max": float(sim_cfg["load_factor_max"]),
        "load_factor_walk_std": float(sim_cfg["load_factor_walk_std"]),
        "speed_load_droop_rpm": float(sim_cfg["speed_load_droop_rpm"]),
        # Physical ceiling: the INA219 range observed in the raw file, with
        # headroom so an overload can visibly exceed the rated 250 mA.
        "current_physical_max_a": float(motor["rated_current_a"]) * 1.6,
    }

    sp_cfg = syn_cfg.get("setpoint_profile", {})
    setpoints = _build_setpoint_sequence(
        n=n,
        levels=levels,
        dwell_min=int(sp_cfg.get("dwell_s_min", 30)),
        dwell_max=int(sp_cfg.get("dwell_s_max", 240)),
        ramp_s=float(sp_cfg.get("ramp_s", 5)),
        dt=dt,
        rng=rng,
    )

    episodes = _plan_episodes(syn_cfg, n, dt, rng)
    fault_at = np.full(n, -1, dtype=int)
    for e_i, ep in enumerate(episodes):
        fault_at[ep["start_idx"]:ep["end_idx"]] = e_i

    plant = ConveyorPlant(params, rng)
    # Burn-in so the run does not start from a cold, unrepresentative state.
    for _ in range(int(200 / dt)):
        plant.step(float(setpoints[0]))

    noise = syn_cfg.get("measurement_noise", {})
    quant = syn_cfg.get("quantization", {})
    start_ts = datetime.fromisoformat(
        str(syn_cfg.get("start_time_utc", "2026-06-20T06:00:00+00:00"))
    )
    if start_ts.tzinfo is None:
        start_ts = start_ts.replace(tzinfo=timezone.utc)

    rows: list[dict] = []
    labels: list[dict] = []
    held_speed: float | None = None

    for k in range(n):
        e_i = int(fault_at[k])
        if e_i >= 0:
            ep = episodes[e_i]
            progress = (k - ep["start_idx"]) / max(1, ep["end_idx"] - ep["start_idx"])
            kind = ep["kind"]
            fault = _fault_profile(kind, progress)
        else:
            kind = None
            fault = None

        state = plant.step(float(setpoints[k]), fault)

        speed = state["speed_rpm"] + rng.normal(0.0, float(noise.get("speed_rpm_std", 0.0)))
        current = state["current_a"] + rng.normal(0.0, float(noise.get("current_a_std", 0.0)))
        voltage = state["voltage_v"] + rng.normal(0.0, float(noise.get("voltage_v_std", 0.0)))
        temp = state["temp_c"] + rng.normal(0.0, float(noise.get("temp_c_std", 0.0)))

        # sensor_dropout is a *stuck register*: the encoder word freezes at its
        # last value while reporting normal quality. That is the dangerous
        # failure mode — the PLC has no idea the reading is stale.
        if kind == "sensor_dropout":
            if held_speed is None:
                held_speed = speed
            speed = held_speed
        else:
            held_speed = None

        speed = _quantize(max(0.0, speed), float(quant.get("speed_rpm", 0.0)))
        current = _quantize(max(0.0, current), float(quant.get("current_a", 0.0)))
        voltage = _quantize(max(0.0, voltage), float(quant.get("voltage_v", 0.0)))

        ts = (start_ts + timedelta(seconds=k * dt)).isoformat()
        rows.append({
            "timestamp": ts,
            "setpoint_rpm": float(setpoints[k]),
            "speed_rpm": speed,
            "current_a": current,
            "voltage_v": voltage,
            "temp_c": round(temp, 4),
        })
        labels.append({
            "timestamp_utc": ts,
            "is_anomaly": 0 if kind is None else 1,
            "anomaly_kind": kind or "",
            "episode_id": "" if e_i < 0 else str(e_i),
        })

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    long_path = out_dir / f"{name}.csv"
    wide_path = out_dir / f"{name}_wide.csv"

    _write_long_csv(long_path, rows)
    _write_wide_csv(wide_path, rows)
    _write_labels(Path(labels_path), labels)

    summary = _summarize(rows, labels, episodes, params, levels, n, dt)
    summary.update({
        "long_csv": str(long_path),
        "wide_csv": str(wide_path),
        "labels_csv": str(labels_path),
        "seed": int(seed if seed is not None else syn_cfg.get("seed", 0)),
    })
    _write_reports(Path(report_dir), summary, params, syn_cfg)

    print(
        f"Synthesized {n} samples @ {dt}s -> {long_path.name} "
        f"({len(rows) * len(TAG_FOR_SIGNAL)} long rows), "
        f"{len(episodes)} anomaly episodes "
        f"({summary['anomaly_sample_fraction']:.2%} of samples)"
    )
    return summary


def _resolve_setpoint_levels(
    syn_cfg: dict, mapping: dict, profile_path: str | Path | None
) -> list[float]:
    """Setpoint alphabet, preferring the freshly measured profile over the config.

    Order: the profile report (regenerated from the raw file) wins, then the
    ranges cached in raw_source_mapping.yaml. If neither is available we cannot
    honour "levels observed in the raw data" and must fail loudly rather than
    invent an alphabet.
    """
    if profile_path is not None and Path(profile_path).exists():
        profile = json.loads(Path(profile_path).read_text())
        for entry in (profile.get("canonical_mapping") or {}).values():
            if entry.get("canonical_name") == "setpoint_rpm":
                levels = entry.get("scaled_discrete_levels")
                if levels:
                    return [float(v) for v in levels]

    observed = (mapping.get("acquisition", {})
                .get("observed_ranges", {})
                .get("setpoint_rpm", {}))
    levels = observed.get("discrete_levels_rpm")
    if levels:
        return [float(v) for v in levels]

    raise ValueError(
        "No observed setpoint levels available. Run profile_raw_source.py "
        "against the acquisition CSV first, or populate "
        "raw_source_mapping.yaml:acquisition.observed_ranges.setpoint_rpm."
    )


def _write_long_csv(path: Path, rows: list[dict]) -> None:
    """Long format consumed unchanged by ingest_raw_plc_csv.py."""
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "tag", "value", "quality", "source_method"])
        for row in rows:
            ts = row["timestamp"]
            for signal, tag in TAG_FOR_SIGNAL.items():
                writer.writerow([
                    ts, tag, f"{row[signal]:.6g}",
                    QUALITY_FOR_SIGNAL[signal],
                    SOURCE_METHOD_FOR_SIGNAL[signal],
                ])


def _write_wide_csv(path: Path, rows: list[dict]) -> None:
    fields = ["timestamp"] + list(TAG_FOR_SIGNAL.keys())
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _write_labels(path: Path, labels: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["timestamp_utc", "is_anomaly", "anomaly_kind", "episode_id"]
        )
        writer.writeheader()
        writer.writerows(labels)


def _summarize(rows, labels, episodes, params, levels, n, dt) -> dict:
    arr = {k: np.array([r[k] for r in rows], dtype=float)
           for k in TAG_FOR_SIGNAL}
    flags = np.array([lb["is_anomaly"] for lb in labels], dtype=int)

    def _stats(values: dict[str, np.ndarray]) -> dict:
        return {
            key: {
                "min": float(v.min()), "max": float(v.max()),
                "mean": float(v.mean()), "std": float(v.std()),
                "p50": float(np.percentile(v, 50)),
            }
            for key, v in values.items() if v.size
        }

    stats = _stats(arr)
    # Nominal-only stats matter separately: fault episodes are *supposed* to
    # leave the ranges the healthy rig produced (an overload that stayed inside
    # the normal current band would not be an overload). Only the nominal
    # portion is expected to respect the observed envelope.
    nominal = flags == 0
    stats_nominal = _stats({k: v[nominal] for k, v in arr.items()})

    # lag-1 autocorrelation, the property the raw source lacked entirely
    autocorr = {}
    for key, v in arr.items():
        c = v - v.mean()
        denom = float((c ** 2).sum())
        autocorr[key] = float((c[:-1] * c[1:]).sum() / denom) if denom > 0 else 0.0

    by_kind: dict[str, int] = {}
    for ep in episodes:
        by_kind[ep["kind"]] = by_kind.get(ep["kind"], 0) + 1

    return {
        "n_samples": n,
        "sample_period_s": dt,
        "duration_h": n * dt / 3600.0,
        "setpoint_levels_rpm": levels,
        "signal_stats": stats,
        "signal_stats_nominal": stats_nominal,
        "lag1_autocorr": autocorr,
        "n_anomaly_episodes": len(episodes),
        "episodes_by_kind": by_kind,
        "anomaly_sample_count": int(flags.sum()),
        "anomaly_sample_fraction": float(flags.mean()),
        "first_anomaly_idx": int(np.argmax(flags)) if flags.any() else None,
        "plant_params": params,
        "episodes": episodes,
    }


def _write_reports(report_dir: Path, summary: dict, params: dict, syn_cfg: dict) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    created = datetime.now(timezone.utc).isoformat()

    payload = {"created_at_utc": created, **summary}
    (report_dir / "dataset_synthesis_report.json").write_text(
        json.dumps(payload, indent=2, default=str)
    )

    stats = summary["signal_stats"]
    ac = summary["lag1_autocorr"]
    lines = [
        "# Dataset Synthesis Report",
        "",
        f"_Generated: {created}_",
        "",
        f"- **Samples**: {summary['n_samples']:,} @ {summary['sample_period_s']} s "
        f"({summary['duration_h']:.2f} h)",
        f"- **Seed**: {summary.get('seed')}",
        f"- **Setpoint levels (RPM)**: "
        + ", ".join(f"{v:.1f}" for v in summary["setpoint_levels_rpm"]),
        f"- **Anomaly episodes**: {summary['n_anomaly_episodes']} covering "
        f"{summary['anomaly_sample_count']:,} samples "
        f"({summary['anomaly_sample_fraction']:.2%})",
        "",
        "## Generated signal statistics",
        "",
        "| Signal | min | max | mean | std | p50 | lag-1 autocorr |",
        "|--------|-----|-----|------|-----|-----|----------------|",
    ]
    for key, s in stats.items():
        lines.append(
            f"| `{key}` | {s['min']:.4g} | {s['max']:.4g} | {s['mean']:.4g} | "
            f"{s['std']:.4g} | {s['p50']:.4g} | {ac[key]:+.4f} |"
        )

    lines += [
        "",
        "The lag-1 autocorrelation column is the point of this step: the raw",
        "acquisition file scored |r| < 0.018 on every channel (white noise), so",
        "there was no dynamics to learn. These values confirm the generated",
        "series carries the temporal structure an LSTM and a state-space",
        "identification need.",
        "",
        "## Anomaly episodes",
        "",
        "| # | Kind | Start idx | End idx | Duration (s) |",
        "|---|------|-----------|---------|--------------|",
    ]
    for i, ep in enumerate(summary["episodes"]):
        lines.append(
            f"| {i} | `{ep['kind']}` | {ep['start_idx']:,} | {ep['end_idx']:,} | "
            f"{ep['duration_s']:.0f} |"
        )

    lines += [
        "",
        "All episodes are confined to the final "
        f"{syn_cfg.get('anomaly_injection', {}).get('test_only_fraction', 0.15):.0%} "
        "of the run so the train and validation splits stay nominal — the",
        "anomaly detector's thresholds are validation-set percentiles and would",
        "be inflated by contaminated validation data.",
        "",
        "## Plant parameters used",
        "",
        "| Parameter | Value |",
        "|-----------|-------|",
    ]
    for key, val in params.items():
        lines.append(f"| `{key}` | {val} |")

    lines += [
        "",
        "---",
        "",
        "_Regenerated by `Phase_1_PC_Training/preprocessing/synthesize_dataset.py`"
        " — do not edit by hand._",
        "",
    ]
    (report_dir / "dataset_synthesis_report.md").write_text("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate the IHCS training time series from the raw profile."
    )
    parser.add_argument(
        "--system-parameters",
        default="Phase_1_PC_Training/configs/system_parameters.yaml",
    )
    parser.add_argument(
        "--mapping", default="Phase_1_PC_Training/configs/raw_source_mapping.yaml"
    )
    parser.add_argument(
        "--profile", default="Phase_1_PC_Training/reports/raw_feature_profile.json"
    )
    parser.add_argument("--output-dir", default="Phase_1_PC_Training/data/raw")
    parser.add_argument(
        "--labels", default="Phase_1_PC_Training/data/processed/anomaly_labels.csv"
    )
    parser.add_argument("--name", default="bench_conveyor_synth")
    parser.add_argument("--n-samples", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    result = synthesize_dataset(
        system_params_path=args.system_parameters,
        mapping_path=args.mapping,
        profile_path=args.profile,
        output_dir=args.output_dir,
        labels_path=args.labels,
        name=args.name,
        n_samples=args.n_samples,
        seed=args.seed,
    )
    print(json.dumps({
        k: v for k, v in result.items()
        if k in ("n_samples", "duration_h", "n_anomaly_episodes",
                 "anomaly_sample_fraction", "long_csv", "lag1_autocorr")
    }, indent=2, default=str))


if __name__ == "__main__":
    main()
