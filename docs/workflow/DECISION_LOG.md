# DECISION_LOG.md — IHCS Architecture and Product Decisions

_Append-only. Add new entries at the bottom._

---

## Entry Template
```
### [YYYY-MM-DD] Decision Title
- **Decision**: What was decided.
- **Rationale**: Why.
- **Alternatives considered**: What else was considered.
- **Impact**: What this affects.
```

---

## Accepted Core Decisions

### [2026-05-03] Phase 2 v1 is advisory-only
- **Decision**: Phase 2 v1 produces advisory JSON only. No autonomous actuation. No PLC writes.
- **Rationale**: Safety-first. Human approval required before any real control action.
- **Alternatives considered**: Closed-loop control (rejected for v1).
- **Impact**: All Phase 2 outputs must include `human_approval_required=true` and `plc_write_allowed=false`.

### [2026-05-03] PPO recommends PID setpoint or delta setpoint only
- **Decision**: PPO action space is `recommended_delta_setpoint_rpm` (or `recommended_setpoint_rpm` if explicitly configured). PPO must not output PWM, motor voltage, torque command, or PID gain write.
- **Rationale**: Maintains PID as the low-level controller. PPO is a high-level advisor.
- **Alternatives considered**: Direct PWM control (rejected — too low-level and unsafe for v1).
- **Impact**: PPO training environment must use setpoint actions only.

### [2026-05-03] SQLite is the canonical historian
- **Decision**: Raw PLC CSV is input transport only. SQLite is canonical. Processed CSV/windows are derived.
- **Rationale**: SQLite provides structured, queryable, auditable history with provenance.
- **Alternatives considered**: PostgreSQL (too heavy for laptop-first), raw CSV (no provenance).
- **Impact**: All ingestion must write to SQLite. All ML dataset exports read from SQLite.

### [2026-05-03] RAG is optional, search/explanation/audit only
- **Decision**: RAG/vector retrieval cannot override safety gates, approve actions, or provide numeric training data.
- **Rationale**: Prevents semantic noise from influencing quantitative model training.
- **Alternatives considered**: Using RAG chunks as training data (rejected).
- **Impact**: RAG chunks must have `used_for_training_numeric=false` in metadata.

### [2026-05-03] Torque estimation priority: drive actual > torque% > Iq > current
- **Decision**: Use best available torque signal; fall back to `Kt * max(current_a - no_load_current_a, 0)`.
- **Rationale**: Maximizes signal quality while remaining practical without direct torque sensor.
- **Impact**: `Kt` and `no_load_current_a` must be configurable in `system_parameters.yaml`.

### [2026-05-03] Docker is dev/smoke-test only
- **Decision**: Docker is not a production deployment layer and not for real PLC communication.
- **Rationale**: Reproducible dev environment without overengineering.
- **Impact**: Docker compose targets Phase 1 training and smoke tests only.

---

## New Entries
_Add below_

### [2026-05-05] GPU training optimization pass
- **Decision**: Upgrade Phase 1 training pipeline to support AWS GPU instances with anti-overfitting improvements.
- **Rationale**: Training on AWS GPU (p3/g4dn/g5) allows longer training runs with stable convergence. Two critical bugs were fixed: (1) best model weights were never restored after early stopping — model used last weights, not best; (2) `weight_decay` was configured but not passed to Adam optimizer.
- **Changes**:
  - `train_lstm_dynamics.py` + `train_lstm_anomaly.py`: GPU device auto-detect, `torch.cuda.amp` mixed precision, `ReduceLROnPlateau` scheduler, `best_state_dict` save+restore, `weight_decay` in Adam, `pin_memory` + `num_workers` in DataLoader.
  - `train_ppo_setpoint.py`: SB3 `device=` arg, `EvalCallback` + `StopTrainingOnNoModelImprovement`, loads best checkpoint after training, TensorBoard logging.
  - YAML configs: `hidden_size` 64→128, `dropout` 0.1→0.3, `batch_size` 64→256, `epochs` 50→200, `patience` 10→20, added `gpu:` section, added `lr_scheduler: plateau`, `min_lr: 1e-6`.
  - New: `train_all_gpu.py` orchestrator, `requirements-aws-gpu.txt`.
- **Alternatives considered**: Cosine annealing scheduler (available as option), larger hidden_size (kept at 128 to avoid over-capacity on small dataset).
- **Impact**: Training now self-corrects LR, prevents last-epoch overfitting via weight restore, and runs ~2x faster on GPU via AMP.

### [2026-05-17] Pivot from PPO to Linear MPC for setpoint recommendation
- **Decision**: Replace PPO-based setpoint advisor with a **Linear Model Predictive Controller (MPC)** using **osqp** as the QP solver. PPO code is archived (not deleted) to `archive/ppo_legacy/`. LSTM anomaly detection is **kept unchanged**.
- **Rationale**:
  1. **Explainability for thesis defense**: Each MPC decision is the solution of an explicit QP — Q, R, N have direct engineering meaning. PPO is a black box with 12+ hyperparameters and no closed-form decision trace.
  2. **Hard constraint handling**: MPC enforces I ≤ I_max, T ≤ T_max as constraints (via soft slacks with high penalty); PPO uses soft reward penalties that can be violated.
  3. **No sim-to-real policy gap**: MPC needs an accurate linear plant model (identifiable from data), but no policy is trained. PPO requires retraining on real data after deployment, which is currently blocked by lack of real PLC data.
  4. **No GPU dependency**: MPC training = system identification (CPU, seconds). PPO required AWS GPU instances.
  5. **Servo conveyor is near-linear** around operating point — appropriate match for Linear MPC. LTV-MPC and NMPC were considered but rejected: see Alternatives.
  6. **Provable stability**: Recursive feasibility and Lyapunov arguments are standard textbook results, can be written into the thesis.
- **Alternatives considered**:
  - **Keep PPO**: rejected — sim-to-real gap, black box, hard to defend.
  - **LTV-MPC (Linear Time-Varying)**: more accurate for wide operating range, but 2x complexity and not needed for the conveyor's near-linear regime around setpoint.
  - **NMPC with CasADi/IPOPT**: would let us reuse LSTM dynamics directly as the prediction model, but real-time solve on Raspberry Pi 4 is high risk (>100ms per solve possible) and rejected for the thesis time-box.
- **Plant model source**: identified from existing simulation data via least-squares (PRBS input on `ServoConveyorSim`). System ID happens in M1. Once real PLC data is available, model can be re-identified.
- **Impact**:
  - Phase 1 training pipeline: `rl_env/`, `train_ppo_setpoint.py`, `train_lstm_dynamics.py` archived. New `Phase_1_PC_Training/identification/identify_plant.py` added. LSTM dynamics training is **no longer needed** for deployment (PPO was its only consumer) — kept archived for thesis comparison only.
  - Phase 2 runtime: PPO inference path in `inference_engine.py` replaced by `mpc_controller.py`. LSTM anomaly path unchanged.
  - Artifact bundle: `ppo_setpoint/` directory replaced by `mpc/` (plant_model.npz, cost_weights.json, constraints.json, horizon_config.json). `lstm_dynamics/` removed from artifact contract.
  - Yocto recipe: adds `python3-osqp` + `python3-scipy`, removes any PPO-related deps. Onnxruntime is kept (LSTM anomaly).
  - Safety invariants: Invariant 5 reframed from PPO action space to MPC action space (same canonical action `recommended_delta_setpoint_rpm`). New Invariant 15: MPC infeasibility must fail-safe (block advisory, do not emit recommendation).
  - Advisory contract: `model_evidence.ppo_policy_version` field renamed to `mpc_controller_version`; new `mpc_solver_status` field added.
- **Migration plan**: M0 (docs) → M1 (system ID) → M2 (MPC code) → M3 (artifact format) → M4 (tests + safety) → M5 (Yocto recipe). See `.tasks/017-mpc-controller.md`.
