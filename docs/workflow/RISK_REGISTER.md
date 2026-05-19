# RISK_REGISTER.md — IHCS Risk Register

_Append-only. Add new entries at the bottom._

---

## Entry Template
```
### [YYYY-MM-DD] Risk Title
- **Likelihood**: Low | Medium | High
- **Impact**: Low | Medium | High | Critical
- **Description**: What the risk is.
- **Mitigation**: How it is/will be mitigated.
- **Status**: Open | Mitigated | Accepted
```

---

## Active Risks

### [2026-05-03] Unknown PLC tag mapping
- **Likelihood**: High (no real PLC connected yet)
- **Impact**: High
- **Description**: Canonical signal names are defined but real PLC register/tag names are `[TBD]`. If mapping is wrong, ingestion will silently drop data.
- **Mitigation**: Use strict validation in ingestion pipeline. Log unmapped tags to `ingestion_errors` table. Make mapping fully configurable in `plc_tag_mapping.yaml`.
- **Status**: Open

### [2026-05-03] Torque estimation accuracy without direct torque sensor
- **Likelihood**: Medium
- **Impact**: Medium
- **Description**: `load_torque_est_nm` derived from current may be inaccurate if Kt or no_load_current is wrong.
- **Mitigation**: Mark estimated torque with `quality=2` (derived). Allow quality filtering in dataset pipeline. Kt must be configurable.
- **Status**: Open

### [2026-05-03] PPO overfitting to simulation — may not generalize to real system
- **Likelihood**: Medium
- **Impact**: High
- **Description**: PPO trained in simulation may recommend setpoints that are safe in simulation but unsafe on real conveyor.
- **Mitigation**: Apply safety envelope at Phase 2 runtime. Human approval mandatory. Start with conservative action bounds `[TBD]`.
- **Status**: Open

### [2026-05-03] Artifact checksum mismatch on corrupted transfer to Raspberry Pi
- **Likelihood**: Low
- **Impact**: Critical
- **Description**: Corrupted or tampered artifact could load wrong model.
- **Mitigation**: Phase 2 must verify checksums on load and fail closed (refuse to run) if invalid.
- **Status**: Open

### [2026-05-03] RAG index missing at runtime
- **Likelihood**: Medium
- **Impact**: Low (RAG is optional)
- **Description**: RAG index may not be present on Raspberry Pi deployment.
- **Mitigation**: Phase 2 must degrade gracefully if RAG index is missing. Advisory output must still be produced without RAG.
- **Status**: Open

---

## New Entries

### [2026-05-17] MPC pivot risks

### [2026-05-17] Plant model identified from simulation, not real hardware
- **Likelihood**: High
- **Impact**: High
- **Description**: M1 identifies (A, B, C, D) from `ServoConveyorSim` excitation, not real PLC data. The simulation itself uses `[TBD]` parameters → the identified model may not match the real plant. MPC predictions and constraint forecasts will be biased.
- **Mitigation**: Treat M1 output as a placeholder. Re-identify from real PLC data before production. The MPC framework supports re-identification without code changes — only `mpc/plant_model.npz` in the artifact needs replacing.
- **Status**: Open

### [2026-05-17] osqp recipe unavailable on Yocto walnascar
- **Likelihood**: Medium
- **Impact**: Medium
- **Description**: `meta-openembedded/meta-python` on the walnascar branch may not provide `python3-osqp`. Without it, the MPC runtime cannot start on the target.
- **Mitigation**: M5 verifies recipe availability early. Fallback: hand-roll a recipe pointing at the upstream osqp aarch64 wheel, or build osqp C library from source and add a Python binding recipe. Document the choice in DECISION_LOG.
- **Status**: Open

### [2026-05-17] MPC solve time exceeds real-time budget on Pi 4
- **Likelihood**: Low (with warm-start) / Medium (without)
- **Impact**: High
- **Description**: With N=20 and 3-state plant, osqp solve time on Pi 4 is expected <5 ms, but cold-start or pathological state may push it past the 10 ms budget. Missing the budget means the advisory tick is late or skipped.
- **Mitigation**: Mandatory warm-start. Pre-build QP problem matrices once at startup. Benchmark in M4 on actual Pi 4 hardware. If exceeded, reduce N stepwise (20 → 15 → 10) before relaxing solver tolerances.
- **Status**: Open

### [2026-05-17] MPC infeasibility under unexpected state values
- **Likelihood**: Medium
- **Impact**: Medium
- **Description**: Real PLC data may produce state vectors outside the synthetic training distribution, causing QP infeasibility (Invariant 15 → block advisory). If this happens frequently, the operator gets no recommendations and the system is effectively offline.
- **Mitigation**: Track `mpc_solver_status` distribution at runtime via the audit log. Soft-constraint slacks (ρ_I, ρ_T) should keep infeasibility rare. If high infeasibility rate is observed, widen constraint bounds and re-identify plant.
- **Status**: Open
