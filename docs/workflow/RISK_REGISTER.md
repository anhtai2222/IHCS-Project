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

### [2026-07-28] Models trained on generated dynamics, not observed dynamics
- **Likelihood**: Certain (this is the current state, not a possibility)
- **Impact**: High
- **Description**: The supplied acquisition file is white noise (see
  DATASET_ISSUES [2026-07-28]), so every trained artifact — the LSTM anomaly
  model, its thresholds, and the MPC plant model — describes a plant model
  written in `synthesize_dataset.py`, not the real conveyor. The measured
  *ranges*, *command alphabet* and *sample period* are real; the *dynamics* are
  not. Reported detection rates and R² values therefore measure how well the
  models learned a process we specified, and are an upper bound on real
  performance.
- **Mitigation**: The provenance is stamped into every generated report
  (`raw_feature_profile.md` says `usable_as_training_timeseries: false`;
  `plant_id_report.md` names its data source). The whole chain re-runs on real
  logs with no code change — `identify_plant --data-csv` and the ingest path
  both take real CSVs. **Do not quote these metrics in the thesis as
  hardware-validated performance.**
- **Status**: Open — closes only when genuine PLC logs are available.

### [2026-07-28] Silently degenerate features are not detected by the pipeline
- **Likelihood**: Medium
- **Impact**: Medium
- **Description**: Two features were found dead or near-dead *after* they had
  been through ingest, derive, export and windowing without a single warning:
  `load_torque_est_nm` was identically zero under the old motor constants, and
  `tracking_error_integral_rpm_s` was pinned at its clamp for 93.7% of samples.
  Both were caught only by an ad-hoc manual audit. Any future config change can
  reintroduce the same class of fault.
- **Mitigation**: Short term — `build_lstm_dataset.py` writes
  `data_quality_report.json` with per-feature min/max/mean; check it after every
  build. Proper fix — add a constant/degenerate-column guard to
  `build_lstm_dataset.py` that fails the build when a feature has zero variance
  or a modal value above ~50%. Not implemented yet.
- **Status**: Open

### [2026-07-28] MPC soft constraints are effectively inert
- **Likelihood**: Certain
- **Impact**: Low (with current protections) / Medium (if relied upon)
- **Description**: `rho_I`/`rho_T` had to be set ~4 orders below their
  physically meaningful values to keep the QP solvable inside the 10 ms budget
  (DECISION_LOG [2026-07-28]). The slack variables report constraint violations
  accurately but do not make the controller avoid them.
- **Mitigation**: Protection comes from the hard input bound `u_max`, from
  `safety_envelope.py`, and from Invariant 15 — all unchanged and tested. Do not
  describe the soft constraints as enforcing current/temperature limits in the
  thesis. Proper fix is per-state QP scaling (OPEN_QUESTIONS #35).
- **Status**: Open

---

## [2026-08-08] Risks from the `ai_training_data6/7.csv` retrain

| # | Risk | Likelihood | Impact | Evidence | Mitigation |
|---|---|---|---|---|---|
| R14 | **Detector alarms on legitimate command changes.** Training data steps the register 1 count / 15–26 s (~2 RPM), so any realistic speed change is out of distribution. A +48 RPM change over 10 s peaks at MSE 1.81 vs a 0.992 warning threshold. | **Certain** — measured | High: operator loses trust in the alarm on day one | DATASET_ISSUES [2026-08-08] #6 | Short term: hold the command steady during demos, or change in ≤10-count steps over ≥5 s; document the ~17 RPM / 5 s envelope. Correct fix: acquire data containing real step changes (#40). |
| R15 | **Plant model has never seen deceleration.** 832 register transitions across both files, zero decreases. | Certain — measured | High for MPC: `A, B` describe deceleration only by assuming linearity, and friction is not symmetric | DATASET_ISSUES [2026-08-08] #1 | Bidirectional or PRBS acquisition before any closed-loop use (#40). MPC remains advisory-only, so no autonomous action rests on it today. |
| R16 | **Command calibration is not portable between acquisitions.** Register ~3200 gave 20.63 V on data4 and 23.94 V on data6/7, unexplained. | High | High: `setpoint_rpm` and `tracking_error_rpm` (a model feature) are built from it | DATASET_ISSUES [2026-08-08] #3 | Re-measure per file set; never carry anchors across. Explain against the drive parameter at commissioning (#39). |
| R17 | **Detection precision is base-rate dependent and easily misread.** 0.688 here vs 0.871 on 2026-08-05 reflects a 17.6% vs 58.7% base rate, not a worse detector. | Medium | Medium: a thesis figure could be quoted misleadingly | MODEL_EXPERIMENT_LOG [2026-08-08] | Base rate is now written into `eval_fault_injection.json` and must be quoted with precision. Agree a convention (#41). |
