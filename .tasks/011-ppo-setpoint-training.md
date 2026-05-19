# 011-ppo-setpoint-training.md — PPO Setpoint Policy Training

## Goal
Train PPO to recommend PID setpoint or delta setpoint in simulation.

## Status
PENDING

## Prerequisites
- Task 010 completed (simulation and PID environment work).
- Task 009 completed (LSTM anomaly model available for observation).

## Instructions
1. Read `shared/safety/safety_invariants.md` — PPO action space constraints.
2. Implement `Phase_1_PC_Training/rl_env/ihcs_gym_env.py`:
   - Wraps servo conveyor simulation as a Gym-compatible environment.
   - Observation: [setpoint_rpm, speed_rpm, tracking_error_rpm, current_a, temp_c, voltage_v, load_torque_est_nm, pid_output_percent, (optional: anomaly_score)].
   - Action: `recommended_delta_setpoint_rpm` (continuous, bounded).
   - Action must NOT be: PWM, motor voltage, torque command, PLC write, PID Kp/Ki/Kd.
   - Reward: tracking_error penalty + current penalty + temperature penalty + setpoint change penalty + unsafe state penalty.
3. Implement `Phase_1_PC_Training/training/train_ppo_setpoint.py`:
   - Uses Stable-Baselines3 PPO (or equivalent).
   - Config: `Phase_1_PC_Training/configs/ppo_setpoint.yaml`.
   - Export `ppo_setpoint/policy.onnx`, `ppo_setpoint/metrics.json`.
   - Export `ppo_setpoint/observation_space.json`, `ppo_setpoint/action_space.json`, `ppo_setpoint/safety_envelope.json`.
4. Implement `Phase_1_PC_Training/evaluation/compare_pid_vs_ppo_pid.py`:
   - Run PID-only baseline.
   - Run PPO+PID (PPO recommends setpoint, PID executes).
   - Generate comparison report.
5. Record results in `MODEL_EXPERIMENT_LOG.md`.

## Output Files
```
Phase_1_PC_Training/rl_env/ihcs_gym_env.py
Phase_1_PC_Training/rl_env/__init__.py
Phase_1_PC_Training/training/train_ppo_setpoint.py
Phase_1_PC_Training/evaluation/compare_pid_vs_ppo_pid.py
Phase_1_PC_Training/evaluation/__init__.py
Phase_1_PC_Training/configs/ppo_setpoint.yaml
Phase_1_PC_Training/tests/test_ppo_env.py
Phase_1_PC_Training/reports/  (gitignored)
```

## Acceptance Criteria
- [ ] PPO Gym env `reset()` and `step()` work.
- [ ] Action space is bounded delta setpoint.
- [ ] No PLC write anywhere.
- [ ] PPO trains and exports `policy.onnx`.
- [ ] PID vs PPO+PID comparison report generated.
- [ ] Tests pass.
