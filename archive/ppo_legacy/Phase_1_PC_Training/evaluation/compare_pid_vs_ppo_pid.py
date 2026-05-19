"""Evaluate PID-only baseline vs PPO+PID on the servo conveyor simulation."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml


def compare_pid_vs_ppo_pid(config_path: str, n_steps: int = 500) -> dict:
    """Run baseline (PID-only) and PPO+PID; save comparison report."""
    with open(config_path) as f:
        cfg = yaml.safe_load(f)

    out_dir = Path(cfg.get("export", {}).get("output_dir",
                   "Phase_1_PC_Training/models/ppo_setpoint"))

    pid_metrics = _run_pid_baseline(cfg, n_steps)
    ppo_metrics = _run_ppo_pid(cfg, out_dir, n_steps)

    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "n_steps": n_steps,
        "pid_baseline": pid_metrics,
        "ppo_pid": ppo_metrics,
        "improvement": {
            "tracking_error_reduction": (
                pid_metrics["mean_tracking_error"] - ppo_metrics["mean_tracking_error"]
            ),
        },
    }

    reports_dir = Path("Phase_1_PC_Training/reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / "pid_vs_ppo_pid.json"
    report_path.write_text(json.dumps(report, indent=2))
    print(f"Comparison report: {report_path}")
    return report


def _run_pid_baseline(cfg: dict, n_steps: int) -> dict:
    from Phase_1_PC_Training.simulation.servo_conveyor_sim import ServoConveyorSim
    from Phase_1_PC_Training.simulation.pid_controller import PIDController

    sim = ServoConveyorSim({
        "motor_time_constant_s": 0.3, "dt": 0.1,
        "rated_speed_rpm": 3000.0, "rated_current_a": 5.0,
        "no_load_current_a": 0.5, "ambient_temp_c": 25.0,
        "thermal_resistance": 0.5, "thermal_mass": 200.0,
        "voltage_v": 48.0, "gear_ratio": 1.0,
    })
    pid = PIDController.default()

    obs = sim.reset(initial_speed=0.0)
    pid.reset()
    target = 1500.0
    errors = []

    for _ in range(n_steps):
        pid_out = pid.step(target, obs["speed_rpm"])
        eff_sp = target * (pid_out / 100.0 + 0.5)
        obs, _ = sim.step(eff_sp)
        errors.append(abs(obs["tracking_error_rpm"]))

    return {
        "mean_tracking_error": float(np.mean(errors)),
        "max_tracking_error": float(np.max(errors)),
        "std_tracking_error": float(np.std(errors)),
    }


def _run_ppo_pid(cfg: dict, out_dir: Path, n_steps: int) -> dict:
    """Run PPO+PID evaluation. Falls back to PID metrics if ONNX not available."""
    onnx_path = out_dir / "policy.onnx"
    if not onnx_path.exists():
        return {"mean_tracking_error": float("nan"),
                "note": "policy.onnx not found — run train_ppo_setpoint first"}

    try:
        import onnxruntime as ort
    except ImportError:
        return {"mean_tracking_error": float("nan"),
                "note": "onnxruntime not installed"}

    from Phase_1_PC_Training.simulation.servo_conveyor_sim import ServoConveyorSim
    from Phase_1_PC_Training.simulation.pid_controller import PIDController

    sess = ort.InferenceSession(str(onnx_path))
    input_name = sess.get_inputs()[0].name

    sim = ServoConveyorSim({
        "motor_time_constant_s": 0.3, "dt": 0.1,
        "rated_speed_rpm": 3000.0, "rated_current_a": 5.0,
        "no_load_current_a": 0.5, "ambient_temp_c": 25.0,
        "thermal_resistance": 0.5, "thermal_mass": 200.0,
        "voltage_v": 48.0, "gear_ratio": 1.0,
    })
    pid = PIDController.default()
    obs_dict = sim.reset(initial_speed=0.0)
    pid.reset()
    target = 1500.0
    current_sp = target
    errors = []

    action_cfg = cfg.get("action", {})
    min_d = float(str(action_cfg.get("min_delta", -200)).replace("[TBD]", "-200"))
    max_d = float(str(action_cfg.get("max_delta", 200)).replace("[TBD]", "200"))

    for _ in range(n_steps):
        obs_vec = np.array([
            obs_dict.get("setpoint_rpm", 0) / 3000.0,
            obs_dict.get("speed_rpm", 0) / 3000.0,
            obs_dict.get("tracking_error_rpm", 0) / 300.0,
            obs_dict.get("current_a", 0) / 10.0,
            obs_dict.get("temp_c", 25) / 80.0,
            obs_dict.get("voltage_v", 48) / 60.0,
            0.0,   # load_torque_est_nm placeholder
            obs_dict.get("pid_output_percent", 50) / 100.0,
        ], dtype=np.float32).reshape(1, -1)

        delta = float(np.clip(
            sess.run(None, {input_name: obs_vec})[0][0, 0], min_d, max_d
        ))
        current_sp = float(np.clip(current_sp + delta, 0, 3000))

        pid_out = pid.step(current_sp, obs_dict["speed_rpm"])
        eff_sp = current_sp * (pid_out / 100.0 + 0.5)
        obs_dict, _ = sim.step(eff_sp)
        obs_dict["pid_output_percent"] = pid_out
        errors.append(abs(obs_dict["tracking_error_rpm"]))

    return {
        "mean_tracking_error": float(np.mean(errors)),
        "max_tracking_error": float(np.max(errors)),
        "std_tracking_error": float(np.std(errors)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config",
                        default="Phase_1_PC_Training/configs/ppo_setpoint.yaml")
    parser.add_argument("--n-steps", type=int, default=500)
    args = parser.parse_args()
    compare_pid_vs_ppo_pid(args.config, args.n_steps)


if __name__ == "__main__":
    main()
