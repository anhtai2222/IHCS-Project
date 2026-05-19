# PRD — IHCS Product Requirements Document

## Product Name
IHCS — Intelligent Hierarchical Control System for Servo Conveyor

## Goal
Build a laptop-first Phase 1 training pipeline and a Raspberry Pi Phase 2 advisory runtime for a servo conveyor system.

## Users
- Control/automation engineers who monitor and tune servo conveyor PID controllers.
- Operators who receive advisory recommendations and decide whether to apply them.

---

## Phase 1 — PC/Laptop Training Pipeline

### Inputs
- Raw PLC/simulation CSV logs (format: `timestamp,tag,value[,quality,source_method]`)
- System parameter configs (`system_parameters.yaml`, `plc_tag_mapping.yaml`)

### Processing
1. Validate raw CSV input.
2. Apply PLC tag mapping.
3. Ingest into SQLite historian.
4. Compute derived signals (tracking_error_rpm, load_torque_est_nm, etc.).
5. Export wide time-series from SQLite.
6. Resample / filter / fill deterministically.
7. Normalize (fit on train split only — no leakage).
8. Split train / validation / test.
9. Create sliding windows.
10. Train LSTM dynamics model.
11. Train LSTM anomaly model.
12. Train PPO setpoint policy in simulation.
13. Evaluate PID baseline vs PPO+PID.
14. Export Raspberry Pi artifact.
15. Optional: build DB-RAG semantic index.

### Outputs
- `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` (artifact folder)
- `Phase_1_PC_Training/artifacts/releases/ihcs_raspi_policy_0.1.0.tar.gz` (deployment package)

---

## Phase 2 — Raspberry Pi Advisory Runtime

### Inputs
- Deployed artifact package.
- Live observation (current PLC state or simulation state).

### Processing
1. Load artifact and verify manifest/checksums.
2. Build runtime observation vector.
3. Run LSTM anomaly inference.
4. Run PPO setpoint inference.
5. Apply safety envelope (clip/block unsafe recommendations).
6. Optional: RAG explanation.
7. Produce advisory JSON.
8. Require human approval.

### Outputs
- Advisory JSON (see `shared/contracts/advisory_contract.md`).
- No PLC write in v1.

---

## Non-Functional Requirements
- Reproducible: configs and metadata snapshots captured with every dataset/artifact.
- Portable: Phase 2 runtime targets Raspberry Pi (ARM, limited memory).
- Auditable: all decisions, errors, risks logged in `docs/workflow/`.
- Safe: advisory-only; safety envelope cannot be bypassed by RAG.

---

## Out of Scope for v1
- Real PLC communication or writes (Phase 3).
- Autonomous actuation.
- PPO outputting PWM, motor voltage, torque command, or Kp/Ki/Kd write.
- RAG overriding safety gates.
- Production deployment automation.

---

## Open Questions
See `docs/workflow/OPEN_QUESTIONS.md`.
