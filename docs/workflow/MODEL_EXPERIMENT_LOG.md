# MODEL_EXPERIMENT_LOG.md — IHCS Model Training Experiments

_Append-only. Record all model training runs, configurations, and results._

---

## Entry Template
```
### [YYYY-MM-DD] Experiment Title
- **Model**: lstm_dynamics | lstm_anomaly | ppo_setpoint
- **Config**: Config file used.
- **Dataset**: Which dataset/run_id.
- **Key hyperparameters**: brief list.
- **Results**: metrics summary.
- **Artifact**: path to exported artifact (if any).
- **Notes**: observations, next steps.
```

---

## Experiments

_None yet. Add entries after task 009, 011._

---

## New Entries

### [2026-05-18] Plant System Identification — Linear MPC plant model (M1)
- **Model**: linear discrete-time state-space `(A, B, C, D)` with operating-point linearization `(x_eq, u_eq)`
- **Config**: `Phase_1_PC_Training/identification/identify_plant.py` defaults
- **Dataset**: PRBS excitation of `ServoConveyorSim` (no real PLC data yet)
- **Key hyperparameters**:
  - state `x = [speed_rpm, current_a, temp_c]` (n=3); input `u = setpoint_rpm` (m=1); output `y = speed_rpm` (p=1)
  - `dt = 0.1 s`, operating point setpoint `1500 RPM`, PRBS amplitude `±200 RPM`, PRBS hold period `8 steps`, `n_steps = 4000`, train/val `80/20`, seed `0`
  - Simulator defaults: `motor_time_constant_s=0.3`, `rated_speed_rpm=3000`, `rated_current_a=5.0`, `no_load_current_a=0.5`, `ambient_temp_c=25`, `thermal_resistance=0.5`, `thermal_mass=200`
- **Results** (validation set, 800 samples):
  - R²(speed_rpm)  = 1.0000  ✅ (gate ≥ 0.95)
  - R²(current_a)  = 0.2937  ⚠️ (gate ≥ 0.70 — documented in report: simulator's current model is non-linear in `|setpoint − speed|`; MPC soft slacks `ρ_I` absorb residual)
  - R²(temp_c)     = 0.9982  ✅ (gate ≥ 0.70)
  - Discrete-pole time constants: τ ≈ 0.17 s, 0.25 s, 87.7 s (two motor modes + one thermal mode — consistent with simulator settings)
- **Artifact**: `Phase_1_PC_Training/models/plant_model_ss.npz` (gitignored), `Phase_1_PC_Training/reports/plant_id_report.md`
- **Notes**: Re-identification mandatory once real PLC data is available. The fit is small-signal around the operating point only — large excursions will see model error absorbed by MPC slack penalties.
