# 009-lstm-training.md — LSTM Model Training

## Goal
Train LSTM dynamics and LSTM anomaly detection models.

## Status
PENDING

## Prerequisites
- Task 008 completed (train_windows.npz available).

## Instructions

### LSTM Dynamics
1. Implement `Phase_1_PC_Training/training/train_lstm_dynamics.py`.
   - Input features: setpoint_rpm, speed_rpm, tracking_error_rpm, current_a, temp_c, voltage_v, load_torque_est_nm, pid_output_percent.
   - Target: future state / next-step prediction.
   - Config: `Phase_1_PC_Training/configs/lstm_dynamics.yaml`.
   - Export `lstm_dynamics/model.onnx` and `lstm_dynamics/metrics.json`.

### LSTM Anomaly
2. Implement `Phase_1_PC_Training/training/train_lstm_anomaly.py`.
   - Reconstruction-based anomaly detection (or similar).
   - Config: `Phase_1_PC_Training/configs/lstm_anomaly.yaml`.
   - Export `lstm_anomaly/model.onnx`, `lstm_anomaly/thresholds.json`, `lstm_anomaly/metrics.json`.

3. Create YAML configs with sensible defaults.
4. Write smoke tests (small synthetic dataset, verify model trains and exports).
5. Record results in `docs/workflow/MODEL_EXPERIMENT_LOG.md`.

## Output Files
```
Phase_1_PC_Training/training/train_lstm_dynamics.py
Phase_1_PC_Training/training/train_lstm_anomaly.py
Phase_1_PC_Training/training/__init__.py
Phase_1_PC_Training/models/lstm_dynamics/  (gitignored)
Phase_1_PC_Training/models/lstm_anomaly/   (gitignored)
Phase_1_PC_Training/configs/lstm_dynamics.yaml
Phase_1_PC_Training/configs/lstm_anomaly.yaml
Phase_1_PC_Training/tests/test_lstm_training.py
```

## Acceptance Criteria
- [ ] Smoke train runs without error on small synthetic dataset.
- [ ] `model.onnx` exported and loadable by onnxruntime.
- [ ] `metrics.json` generated with train/val metrics.
- [ ] `thresholds.json` generated for anomaly model.
- [ ] Tests pass.
- [ ] Results recorded in MODEL_EXPERIMENT_LOG.
