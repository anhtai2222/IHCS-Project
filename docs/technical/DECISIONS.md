# DECISIONS.md — IHCS Key Technical Decisions

_Cross-reference with `docs/workflow/DECISION_LOG.md` for the full log._

---

## D1 — Phase 2 v1 is Advisory-Only
Phase 2 v1 produces advisory JSON and requires human approval. No autonomous actuation. No PLC writes.
Future Phase 3 may add closed-loop support after safety validation.

## D2 — PPO Recommends PID Setpoint Only
PPO action space is `recommended_delta_setpoint_rpm` (or `recommended_setpoint_rpm` if configured).
PPO must not output: PWM, motor voltage, torque command, actuator command, PLC write, PID Kp/Ki/Kd.
PID is the low-level controller.

## D3 — SQLite is the Canonical Historian
Raw PLC CSV is input transport only. All ingestion writes to SQLite. All ML dataset generation reads from SQLite.
SQLite provides structured provenance, quality flags, run tracking, and derived signal lineage.

## D4 — Derived Signals Use quality=2
Derived signals (tracking_error_rpm, load_torque_est_nm, etc.) are stored in SQLite with `quality=2`.
Formula provenance is stored in `derived_signal_definitions`.

## D5 — Scaler Fitted on Train Split Only
Normalization scaler is fit exclusively on the train split. Validation and test sets are transformed only.
This prevents data leakage from future samples into the training distribution.

## D6 — Torque Estimation Priority
1. Drive actual torque (if available) — `load_torque_nm`, quality=1
2. Torque percent × rated torque — quality=2
3. Iq current × Kt — quality=2
4. `Kt * max(current_a - no_load_current_a, 0)` — quality=2

Kt and no_load_current_a are configurable in `system_parameters.yaml`.

## D7 — RAG is Search/Explanation/Audit Only
RAG chunks must have `used_for_training_numeric=false`. RAG cannot override safety gates, approve actions, or write PLC.
Numeric model training reads SQLite directly.

## D8 — Invalid Artifact Checksum Fails Closed
Phase 2 must verify SHA256 checksums on artifact load. If invalid: refuse to start, log error, produce no advisory output.

## D9 — Docker is Dev/Smoke-Test Only
Docker is not a production control layer. Docker compose is for Phase 1 development and smoke tests.
Not for real PLC communication or production deployment automation.

## D10 — ONNX for Cross-Platform Model Export
Models are exported as ONNX for portability between PC training environment and Raspberry Pi inference.
ONNX Runtime is available on ARM/Raspberry Pi.
