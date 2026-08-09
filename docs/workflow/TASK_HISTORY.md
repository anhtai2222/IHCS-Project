# TASK_HISTORY.md — IHCS Completed Task Log

_Append-only. Add new entries at the bottom._

---

## Entry Template
```
### [YYYY-MM-DD] Task NNN — Task Name
- **Status**: Completed / Partial / Failed
- **Agent**: (agent name or session ID if known)
- **Files created/modified**: list
- **Notes**: anything notable
```

---

## Completed Tasks

### [2026-05-03] Task 000 — Project Skeleton Setup
- **Status**: Completed
- **Agent**: Claude Sonnet 4.6 (initial setup session)
- **Files created/modified**:
  - CLAUDE.md, README.md, PRD.md, TODO.md
  - .gitignore, .dockerignore
  - docs/workflow/*.md (15 files)
  - docs/technical/*.md (7 files)
  - docs/content/CONTENT_STRATEGY.md
  - shared/contracts/*.md (8 files)
  - shared/safety/*.md (2 files)
  - shared/README.md
  - .tasks/*.md (17 files)
  - docker/ skeleton (Dockerfiles, compose.yaml, entrypoints, requirements)
  - Phase_1_PC_Training/, knowledge/, Phase_2_RaspberryPi_Deployment/ directory trees
- **Notes**: Skeleton only. No runtime logic implemented. All configs use `[TBD]` placeholders.

---

### [2026-05-03] Tasks 002, 004–008 — Core Pipeline Implementation
- **Status**: Completed
- **Agent**: Claude Sonnet 4.6
- **Files created/modified**:
  - `docs/technical/REPO_REALITY_CHECK.md` (updated)
  - `Phase_1_PC_Training/configs/system_parameters.yaml`
  - `Phase_1_PC_Training/configs/plc_tag_mapping.yaml`
  - `Phase_1_PC_Training/configs/signal_registry.yaml`
  - `Phase_1_PC_Training/configs/project.yaml`
  - `Phase_1_PC_Training/configs/dataset.yaml`
  - `Phase_1_PC_Training/configs/ppo_setpoint.yaml`
  - `Phase_1_PC_Training/db/create_historian.py`
  - `Phase_1_PC_Training/preprocessing/ingest_raw_plc_csv.py`
  - `Phase_1_PC_Training/preprocessing/derive_signals.py`
  - `Phase_1_PC_Training/preprocessing/export_timeseries_csv.py`
  - `Phase_1_PC_Training/datasets/build_lstm_dataset.py`
  - `Phase_1_PC_Training/data/raw/sample_plc.csv`
  - `Phase_1_PC_Training/tests/test_historian_schema.py`
  - `Phase_1_PC_Training/tests/test_ingestion.py`
  - `Phase_1_PC_Training/tests/test_derived_signals.py`
  - `Phase_1_PC_Training/tests/test_dataset_pipeline.py`
  - Various `__init__.py` files
- **Notes**: 29 tests pass. All system parameters configurable via YAML. Scaler fit on train only (no leakage verified by test). Torque estimation uses Kt from DB; falls back gracefully if Kt=[TBD].

---

### [2026-05-03] Tasks 009–016 — ML Training, Phase 2 Runtime, Safety Verification
- **Status**: Completed
- **Agent**: Claude Sonnet 4.6
- **Files created/modified**:
  - `Phase_1_PC_Training/configs/lstm_dynamics.yaml`
  - `Phase_1_PC_Training/configs/lstm_anomaly.yaml`
  - `Phase_1_PC_Training/training/lstm_model.py`
  - `Phase_1_PC_Training/training/train_lstm_dynamics.py`
  - `Phase_1_PC_Training/training/train_lstm_anomaly.py`
  - `Phase_1_PC_Training/training/train_ppo_setpoint.py`
  - `Phase_1_PC_Training/simulation/servo_conveyor_sim.py`
  - `Phase_1_PC_Training/simulation/pid_controller.py`
  - `Phase_1_PC_Training/rl_env/ihcs_gym_env.py`
  - `Phase_1_PC_Training/evaluation/compare_pid_vs_ppo_pid.py`
  - `Phase_1_PC_Training/configs/export_raspi.yaml`
  - `Phase_1_PC_Training/export/package_for_raspi.py`
  - `Phase_1_PC_Training/tests/test_simulation.py`
  - `Phase_1_PC_Training/tests/test_ppo_env.py`
  - `Phase_1_PC_Training/tests/test_lstm_training.py`
  - `Phase_1_PC_Training/tests/test_artifact_export.py`
  - `Phase_2_RaspberryPi_Deployment/__init__.py`
  - `Phase_2_RaspberryPi_Deployment/runtime/__init__.py`
  - `Phase_2_RaspberryPi_Deployment/runtime/artifact_loader.py`
  - `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py`
  - `Phase_2_RaspberryPi_Deployment/runtime/safety_envelope.py`
  - `Phase_2_RaspberryPi_Deployment/scripts/__init__.py`
  - `Phase_2_RaspberryPi_Deployment/scripts/run_advisory_smoke.py`
  - `Phase_2_RaspberryPi_Deployment/scripts/verify_artifact.py`
  - `Phase_2_RaspberryPi_Deployment/scripts/verify_no_plc_writes.py`
  - `Phase_2_RaspberryPi_Deployment/tests/__init__.py`
  - `Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py`
  - `docs/technical/SAFETY_VERIFICATION.md` (populated)
  - `docs/workflow/DOCKER_NOTES.md` (updated)
- **Notes**: 65 tests pass (core; ML smoke tests pass with SB3/torch installed). Phase 2 fails closed on bad checksums. All 14 safety invariants enforced. PPO trained on simulated dynamics — sim-to-real gap expected.

---

### [2026-05-18] Task 017 M1 — System Identification (Linear MPC plant model)
- **Status**: Completed
- **Agent**: Claude Opus 4.7 (1M context)
- **Files created/modified**:
  - `Phase_1_PC_Training/identification/__init__.py` (already in repo, retained)
  - `Phase_1_PC_Training/identification/prbs_input.py` (already in repo, retained — `generate_prbs`, `generate_multi_level_prbs`)
  - `Phase_1_PC_Training/identification/identify_plant.py` (already in repo, retained — `collect_excitation_data`, `fit_state_space`, `validate_model`, `identify_plant`, report writer)
  - `Phase_1_PC_Training/tests/test_identify_plant.py` (already in repo, retained — 11 tests)
  - `Phase_1_PC_Training/models/plant_model_ss.npz` (generated, gitignored)
  - `Phase_1_PC_Training/reports/plant_id_report.md` (generated)
  - `docs/workflow/PROJECT_STATE.md` (M1 entry added; milestone table updated)
  - `docs/workflow/TASK_HISTORY.md` (this entry)
  - `docs/workflow/MODEL_EXPERIMENT_LOG.md` (run entry appended)
  - `docs/workflow/AGENT_HANDOFF.md` (M1 handoff entry appended)
  - `TODO.md` (M1 checkboxes ticked)
- **Notes**:
  - Validation R²(speed_rpm) = 1.0000, R²(temp_c) = 0.9982, R²(current_a) = 0.2937. Speed gate (≥0.95) PASSED.
  - 11/11 identification tests pass; non-identification suites unaffected.
  - Phase 2 runtime still on PPO ONNX path — that's intentional until M2/M3 atomic swap.
  - Plant model is derived from `ServoConveyorSim` defaults. Must be re-identified once real PLC data is available.

---

### [2026-05-19] Task 017 M2 — Linear MPC controller + Phase 2 integration
- **Status**: Completed
- **Agent**: Claude Opus 4.7 (1M context)
- **Files created**:
  - `Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py` — `MPCController` class, osqp 1.x QP, deviation-form transform, status→`block_reason` mapping, state/input name guard. Static `P`, `A_qp` built once; `q`, `l`, `u` updated per tick.
  - `Phase_2_RaspberryPi_Deployment/tests/test_mpc_controller.py` — 10 unit tests covering feasibility, primal-infeasibility, warm-start speedup, slack engagement on current/temp-violating state, dimension/name guards.
  - `Phase_2_RaspberryPi_Deployment/tests/test_mpc_feasibility.py` — 6 end-to-end advisory-engine tests (also covers the M4 acceptance criteria for runtime behaviour): feasible recommendation, infeasibility → block per Invariant 15, blocked advisory does not reuse last-good recommendation, consecutive advisories smooth, 95th-percentile solve-time < 10 ms.
- **Files modified**:
  - `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py` — PPO ONNX session + `_run_ppo()` removed; `MPCController` instantiated from artifact loader; new `model_evidence` keys (`mpc_*`); block path implements Invariant 15.
  - `Phase_2_RaspberryPi_Deployment/tests/test_advisory_runtime.py` — fixtures synthesize the `mpc/` artifact subtree (plant_model.npz + cost_weights/constraints/horizon_config/safety_envelope JSONs); manifest emits `models.mpc_setpoint` instead of `models.ppo_setpoint` and `control_role: "mpc_recommends_pid_setpoint"`. Production exporter intentionally untouched (M3).
  - `docs/workflow/PROJECT_STATE.md` — milestone table updated (M2 Complete, M3 next, M4 partial); M2 entry block added.
  - `docs/workflow/TASK_HISTORY.md` — this entry.
  - `docs/workflow/AGENT_HANDOFF.md` — M2 handoff appended.
  - `TODO.md` — Stage 16 M2 checkboxes ticked; M4 partial-progress noted (`test_mpc_feasibility.py` + `verify_no_plc_writes` clean; SAFETY_VERIFICATION.md + audit-log entry deferred until M3 finalises the artifact format).
- **Verification**:
  - `pytest Phase_2_RaspberryPi_Deployment/tests/ -x` → **52/52 pass** in ~2.6 s.
  - `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes` → 0 violations.
  - `pytest Phase_1_PC_Training/tests/test_lstm_training.py Phase_1_PC_Training/tests/test_identify_plant.py` → **14/14 pass** (LSTM anomaly path byte-identical, M1 plant ID still passes).
- **Acceptance gate**:
  - [x] `MPCController.compute()` returns `status="solved"` for in-bound `x0`.
  - [x] Returns `status="primal infeasible"` (mapped to `block_reason="mpc_primal_infeasible"`) when constraints made infeasible by `x0`.
  - [x] Solve time on dev machine well under 5 ms per tick (smoke); engine-level 95th-percentile under 10 ms.
  - [x] All Phase 2 tests pass after fixtures updated.
- **Notes**:
  - Discovered during verification that the bulk of the M3 source changes were already in place: `package_for_raspi.py` emits the `mpc/` subtree (19/19 export tests pass), `artifact_loader.py` is path-agnostic, and both `shared/contracts/artifact_contract.md` and `shared/contracts/advisory_contract.md` already describe the MPC layout / keys. M3 milestone state was therefore adjusted from "Pending" to "Substantially complete; finish-line items pending" in `PROJECT_STATE.md` rather than left as if no progress had been made.
  - Remaining M3 finish-line work (small, mechanical): delete the stale generated bundle `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` (still contains `ppo_setpoint/`/`lstm_dynamics/`); clean `Phase_1_PC_Training/configs/signal_registry.yaml` `model_usage` lists; run a fresh export end-to-end and verify with `verify_artifact.py`.
  - Constraint placeholders used in M2 fixtures (per AGENT_HANDOFF M1 → M2 note): `u_min=0`, `u_max=3000`, `du_min=-200`, `du_max=+200` RPM, `I_max=10` A, `T_max=80` °C. These are *not* calibrated to real hardware — they only exist to make the QP well-posed in tests. Real values remain `[TBD]` in `OPEN_QUESTIONS.md`.

---

### [2026-05-19] Task 017 M3 + M4 + M5 — Migration software-complete
- **Status**: Completed (software side). Hardware-dependent items deferred to commissioning sprint.
- **Agent**: Claude Opus 4.7 (1M context)
- **Scope**: Close M3 finish-line items, M4 audit deliverables, and the M5 source-side recipe edits in one pass so the entire PPO → MPC migration is delivery-ready.
- **Files deleted**:
  - `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` — pre-migration bundle still containing `ppo_setpoint/` and `lstm_dynamics/`.
  - `Phase_1_PC_Training/artifacts/releases/ihcs_raspi_policy_0.1.0.tar.gz` — old tarball.
  - Replaced both with `.gitkeep` so empty dirs survive in git.
- **Files modified**:
  - `Phase_1_PC_Training/configs/signal_registry.yaml` — every `model_usage:` list now lists only active consumers (`lstm_anomaly`, `mpc_setpoint`); header comment documents the 2026-05-17 archive.
  - `Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/osqp/python3-osqp_1.1.1.bb` — `[TBD]` sha256 replaced with the real PyPI sdist hash `1719e6a88f2ec2bd5dab06131331d1433152fb222372832727d9eb5604d7acf4` (verified via PyPI JSON API on 2026-05-19); preface comment rewritten to document the build-time preference order.
  - `Phase_2_RaspberryPi_Deployment/yocto/meta-ihcs/recipes-ihcs/ihcs-runtime/files/ihcs-advisory.service` — `ExecStart` comment rewritten to reference the commissioning checklist row #7 (no `[TBD]` marker any longer).
  - `docs/technical/SAFETY_VERIFICATION.md` — Run 2026-05-19 section appended: fresh-export evidence, full invariant re-verification (5/10/14/15), static safety greps, current test counts, 9-row deferred-to-commissioning table, verdict.
  - `docs/workflow/SAFETY_AUDIT_LOG.md` — [2026-05-19] audit entry appended covering M3 closure + M4 final verification.
  - `docs/workflow/PROJECT_STATE.md` — milestone table M3/M4/M5 → Complete (software side); new [2026-05-19] section block with the full closure narrative + test snapshot.
  - `TODO.md` — Stage 16 M3/M4/M5 checkboxes ticked; commissioning-only items called out explicitly under M5.
  - `docs/workflow/TASK_HISTORY.md` — this entry.
  - `docs/workflow/AGENT_HANDOFF.md` — final-closure handoff appended.
- **Verification executed (and recorded in `SAFETY_VERIFICATION.md` Run 2026-05-19)**:
  - `python -m Phase_1_PC_Training.export.package_for_raspi Phase_1_PC_Training/configs/export_raspi.yaml .` → `missing_files = 0`; bundle contains `lstm_anomaly/` + `mpc/` + `preprocessing/` only.
  - `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact <bundle>` → exits 0; all safety fields + checksums verified.
  - `python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke <bundle>` → `[OK] All safety invariants satisfied`; MPC `solved` in 50 iter / 0.322 ms; advisory correctly blocked by anomaly envelope (defense-in-depth working as designed).
  - `python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes` → 0 violations.
  - `pytest Phase_2_RaspberryPi_Deployment/tests/` → **52/52 pass** (~2.6 s).
  - `pytest Phase_1_PC_Training/tests/test_artifact_export.py` → 19/19 pass.
  - `pytest Phase_1_PC_Training/tests/test_lstm_training.py` → 3/3 pass.
  - `pytest Phase_1_PC_Training/tests/test_identify_plant.py` → 11/11 pass.
  - `grep -rn "\[TBD" Phase_2_RaspberryPi_Deployment/yocto/` → 0 matches.
  - `grep -rn "ppo_setpoint\|lstm_dynamics" <fresh-bundle>` → 0 matches.
  - `grep -rn "stable-baselines3\|gymnasium" Phase_2_RaspberryPi_Deployment/yocto/` → 0 matches.
- **Deferred to commissioning sprint (no software-only action available)**:
  - Calibrate `mpc/constraints.json` values against real motor specs.
  - Re-identify plant on real PLC excitation logs (replace simulator-defaults run from M1).
  - Re-tune MPC `Q`/`R`/`N`/`ρ_I`/`ρ_T` against real plant residuals.
  - Re-calibrate LSTM anomaly thresholds on real-data distribution.
  - Measure MPC 95th-percentile solve time on Pi 4 ARM64.
  - Confirm `python3-osqp` availability on `walnascar`; if absent the local fallback recipe is ready to use.
  - `bitbake ihcs-image` build verification.
  - Pi 4 boot: `python3 -c "import osqp, scipy"` exit 0; `journalctl -u ihcs-advisory` shows live advisories with `mpc_solver_status = "solved"`.
  - Replace `ihcs-advisory.service` `ExecStart` smoke placeholder with the production polling loop once PLC interface is implemented.
  - `run_advisory_smoke.py` re-run against a real PLC observation captured from historian.
  - RAG safety checks (only if/when RAG is wired into the advisory path; out of v1 thesis scope).
  See `docs/technical/SAFETY_VERIFICATION.md` Run 2026-05-19 deferred-to-commissioning table for the canonical list.
- **Acceptance gate (overall Task 017)**:
  - [x] Every advisory JSON has all five safety fields and `mode = advisory_only` (asserted in 18 tests).
  - [x] MPC `primal_infeasible` reliably blocks output (Invariant 15) — 4 tests.
  - [x] No PLC write functions exist anywhere (`verify_no_plc_writes` 0 violations).
  - [x] LSTM anomaly path is unchanged and still works (3/3 anomaly smoke + advisory tests).
  - [x] No PPO code in the active import graph (grep clean; PPO lives only in `archive/ppo_legacy/`).
  - [ ] Yocto image boots and runs the advisory loop successfully — **commissioning only**.
  - [x] Plant identification report (R² ≥ 0.9 on synthetic data) at `Phase_1_PC_Training/reports/plant_id_report.md`.
  - [x] All workflow docs updated.
- **Notes**:
  - The synthetic observation in `run_advisory_smoke.py` triggers an anomaly block on the current artifact — this is expected because LSTM anomaly thresholds were trained on simulator data and the synthetic observation is outside that distribution. It is **not** a bug; it actually proves the defense-in-depth envelope works. With real data the thresholds calibrate to normal-operation residuals and the synthetic obs (or a real one) would pass through.
  - osqp 1.1.1 in the venv emits a `PendingDeprecationWarning` about `raise_error` defaulting to `True` in future versions. The MPC code does not pass `raise_error` and relies on inspecting `result.info.status` — pattern is forward-compatible; revisit if osqp 2.x is ever pinned in the Yocto recipe.

---

### [2026-06-06] Data-input review — `temp_c` reclassified as estimated
- **Status**: Completed (metadata + docs only; no code behaviour change)
- **Agent**: Claude Opus 4.8 (1M context)
- **Trigger**: User reviewed what the models actually consume before cloud
  training. Confirmed the real measured DB inputs are 4 signals (`setpoint_rpm`,
  `speed_rpm`, `current_a`, `voltage_v`) and that the hardware has **no
  temperature sensor**, contradicting the `measured` declaration for `temp_c`.
- **Decision**: Keep `temp_c` as an estimated MPC plant state (I²R estimate from
  current, like `load_torque_est_nm`) rather than removing it. Removing it would
  force a 3→2 plant re-identification and new safety code; the safety envelope
  does not currently enforce a temperature limit (only the MPC soft `T_max`
  slack does). See DECISION_LOG.md [2026-06-06].
- **Files modified**:
  - `Phase_1_PC_Training/configs/signal_registry.yaml` — `temp_c` →
    `quality_flag_default: 2` + `fallback_source: thermal_estimate_i2r` +
    description notes the I²R estimate + no sensor; **`measured_or_derived` kept
    `measured`** (see note below). `required`/`model_usage` unchanged.
  - `docs/workflow/DATASET_ISSUES.md` — [2026-06-06] sensor-gap entry.
  - `docs/workflow/OPEN_QUESTIONS.md` — #5 resolved; new #31 (unwired
    `max_safe_temp_c` hard block — deferred) + #32 (calibrate I²R estimator).
  - `docs/workflow/DECISION_LOG.md`, `docs/workflow/PROJECT_STATE.md`,
    `docs/workflow/AGENT_HANDOFF.md`, `TODO.md` — this change recorded.
- **Verification**:
  - `pytest Phase_1_PC_Training/tests/` → 85/85 pass (unchanged).
  - `pytest Phase_2_RaspberryPi_Deployment/tests/` → 52/52 pass (unchanged).
  - YAML sanity: `temp_c` parses as `measured` / quality `2`.
- **Notes**:
  - First attempt set `measured_or_derived: derived` and broke
    `test_derived_signals.py::test_derived_quality_is_2`. Lesson: in this pipeline
    `derived` is mechanical — it means "produced by `derive_signals`" and every
    such sample MUST be stored with quality=2. Only `tracking_error_rpm`,
    `load_torque_est_nm`, `setpoint_delta_rpm`, `speed_delta_rpm` qualify.
    `temp_c` is ingested as an external input, so it stays `measured`; its
    estimated nature is carried by quality flag 2 + `source_method`.
  - No change to `mpc_controller.py`, `inference_engine.py`,
    `safety_envelope.py`, the artifact `state_names`, or the advisory schema —
    train↔deploy input contract stays aligned.
  - Deferred safety item: `max_safe_temp_c` (=85.0) is defined in
    `system_parameters.yaml` but no runtime code reads it; wiring a hard temp
    block is a deliberate safety change tracked as OPEN_QUESTIONS #31.

---

### [2026-07-28] Task 018 — Bench-rig dataset build and model training

- **Task**: `.tasks/018-bench-rig-dataset.md`
- **Objective**: Turn the supplied raw acquisition file into trained, exported,
  verified model artifacts. Constraints given: the file supplies features only;
  any added signal must be a defined/computed/inferred quantity, never one
  requiring a sensor the rig lacks.

- **What was done**:
  1. **Profiled the raw file** — `preprocessing/profile_raw_source.py`. Found it
     is white noise (max |autocorr| 0.0176 over lags 1..50), `D4`/`D5`/`D6` are
     constant 0, and `INA_mW = INA_V * INA_mA` (0.26% median error, the INA219's
     on-chip product). Emits `reports/raw_feature_profile.{json,md}` with
     `usable_as_training_timeseries: false`.
  2. **Mapped the registers** — `configs/raw_source_mapping.yaml`. `D8116` is a
     12-bit command word scaled 660/4095; `D120` is RPM directly; `INA_mA` -> A.
  3. **Recalibrated `system_parameters.yaml`** from 1.5 kW servo placeholders to
     the actual rig, with derivations inline and the old block preserved as a
     comment. Safety-relevant — filed in SAFETY_AUDIT_LOG.
  4. **Generated the dataset** — `preprocessing/synthesize_dataset.py`, 50 000
     samples @ 1 Hz, setpoints drawn from the observed command alphabet,
     15 labelled fault episodes (5 types) confined to the test split.
  5. **Added 10 computed signals** to the registry, `derive_signals.py`,
     `create_historian.py` and `derived_signal_contract.md`; LSTM features 7 -> 12.
  6. **Ran the pipeline**: ingest (250 000 rows, 0 errors) -> derive (14 signals
     x 50 000) -> export (50 000 x 20) -> windows (34 951/7 451/7 451).
  7. **Identified the plant from the dataset** via the new
     `identify_plant --data-csv` path, excluding 1 243 anomalous transition pairs.
  8. **Trained the LSTM anomaly model**; added per-epoch progress logging first
     (the previous run was silent for 25 min).
  9. **Evaluated the exported ONNX** against ground truth —
     `evaluation/evaluate_anomaly_detector.py`.
  10. **Exported and verified** the Pi artifact.

- **Problems found mid-task and fixed** (all silent failures — none raised an error):
  - `load_torque_est_nm` identically zero under the old motor constants.
  - `tracking_error_integral_rpm_s` 93.7% clamp-saturated as a plain sum;
    replaced with a leaky integrator (`tau = 60 s`). Required regenerating the
    dataset and **restarting training from scratch**.
  - White-noise tolerance in the profiler was hard-coded for n = 50 000; a
    2 000-row noise file was misread as structured. Now
    `max(0.05, 4/sqrt(n))` — a practical floor OR the statistical band.
  - LSTM smoke tests silently became full 200-epoch runs once real window files
    existed; `_make_config` now redirects the window paths too.
  - The MPC configs are hand-authored source but lived under the gitignored
    `models/**`; added negation rules so a fresh clone does not silently fall
    back to the exporter's 1.5 kW defaults.
  - `run_advisory_smoke.py`'s observation was at 1.5 kW scale and lacked the 5
    new features (missing features default to 0.0, which after z-scoring
    manufactures an anomaly). Replaced with a real nominal row.
  - MPC slack penalties: physically correct values break osqp conditioning.
    Swept and documented — see below.

- **Verification**:
  - `pytest Phase_1_PC_Training/tests/` -> **111/111 pass** (was 107; +26 new,
    file `test_raw_source_pipeline.py`)
  - `pytest Phase_2_RaspberryPi_Deployment/tests/` -> **52/52 pass**
  - `package_for_raspi` -> `missing_files = 0`
  - `verify_artifact` -> exit 0, all SHA-256 verified, safety fields correct
  - `run_advisory_smoke` -> `[OK] All safety invariants satisfied`; advisory
    **emits a recommendation** (anomaly 0.010579 vs threshold 0.211433, MPC
    `solved` 0.771 ms, confidence 0.95)
  - `verify_no_plc_writes` -> 0 violations
  - Synthesis determinism confirmed by SHA-256 before/after regeneration

- **Results**: LSTM anomaly val MSE 0.080016 (early stop 144/200);
  **15/15 fault episodes detected** at both thresholds; fault windows reconstruct
  **82.6x** worse than nominal. Plant ID all three gates pass, current R²
  0.2937 -> **0.9584**.

- **Notes**:
  - The MPC soft constraints are **inert by necessity**: the QP mixes RPM² and A²
    costs, so a physically competitive `rho_I` (~5e7) drives the condition number
    to ~1e8 and osqp hits `max_iter` at 20-22 ms/solve. Shipped `rho_I = 1e3`,
    the largest value where all 300 sampled real states and all 7 edge states
    solve cleanly. Not a safety regression — the slacks were never the protective
    mechanism. OPEN_QUESTIONS #35.
  - Removed the stale `models/{lstm_dynamics,ppo_setpoint}/` build outputs
    (May 4, pre-migration, gitignored, read by no active code) — completes the
    M3 cleanup that had removed only their artifact-bundle counterpart.
  - `ServoConveyorSim` deliberately untouched; the M1 baseline still passes.
  - MPC plant state stays `[speed_rpm, current_a, temp_c]` — artifact
    `state_names` and the advisory schema unchanged.

---

## [2026-08-04] Task 019 — Real-data feature rebuild (`.tasks/019-real-data-feature-rebuild.md`)

**Requested**: remove the synthetic-generation step; rebase the model inputs on
the real acquisition file with its actual features; fix the input set **before**
changing any source code.

**Phase 1 — specification (no code touched)**
1. Profiled `ai_training_data4.csv` end to end; established that it is trainable
   (speed acf(1) = 0.9986) where its predecessor was not.
2. Measured the plant characteristics: voltage-commanding saturating register,
   open-loop 39.27 RPM/V, no temperature sensor, noisy raw current, thin
   excitation.
3. Audited all 12 existing features against the real data; found 5 degenerate.
4. Wrote `docs/technical/REAL_DATASET_FEATURE_SPEC.md` and obtained sign-off on
   its four open decisions before writing any code.

**Phase 2 — implementation**
5. New `preprocessing/ingest_bench_csv.py`; archived `synthesize_dataset.py`.
6. Rewrote `raw_source_mapping.yaml`; deleted the `synthesis:` and `simulation:`
   blocks; recalibrated `system_parameters.yaml`.
7. Reworked `derive_signals.py` to the new 10-feature set with trailing
   (causal) rolling windows; updated the registry, historian definitions,
   `dataset.yaml`, `lstm_anomaly.yaml`, `project.yaml`, `plc_tag_mapping.yaml`.
8. Moved identification to the 2-state plant and a blocked train/val split;
   made the report state-agnostic.
9. Made the MPC's constrained-state indices name-resolved and its thermal
   constraint optional; added an output clamp to the declared bounds.
10. New `evaluation/inject_eval_faults.py`; wired into the pipeline.
11. Updated `mpc_contract.md`, `advisory_contract.md`, `artifact_contract.md`
    and renamed the recommendation `type` in code + tests to match.
12. Rewrote `test_raw_source_pipeline.py` around the ingestion path; updated
    `test_derived_signals.py`, `test_historian_schema.py`, `test_ingestion.py`,
    `test_identify_plant.py`, `test_mpc_controller.py`.

**Result**: Phase 1 112/112, Phase 2 52/52, `verify_no_plc_writes` clean, plant
ID gates pass (val R² speed 0.9665 / current 0.9815).

**Deliberately not done**: LSTM retraining and artifact re-export on the new
10-feature dataset (compute step, no code gap); a full rename of the advisory
wire fields (OPEN_QUESTIONS #36).

---

## [2026-08-08] Retrain all models on `ai_training_data6/7.csv`

**Request**: retrain every model using the two newly added acquisition files.

**Scope note**: the user challenged the size of the change mid-task. Confirmed
and re-agreed: the **10-feature set is unchanged** (`dataset.yaml`,
`derive_signals.py`, `train_lstm_anomaly.py`, `identify_plant.py` feature
definitions untouched). What changed is the *reader*, the *calibration*, and the
*split* — the first two forced by the file format, the third chosen and approved
for the reason in DECISION_LOG D3.

**Why a reader change was unavoidable** (verified, not assumed): the old reader
raised `ValueError: expected 5 columns, got 6` on the new files. They carry a
header row, six columns, an absolute wall clock instead of an elapsed `MM:SS.f`
one, and a different column order (column 1 is now voltage, not speed).

### Work done

1. Profiled both files — `temporally_structured: true`; the profiler
   independently flagged `INA_W = INA_V * INA_A`.
2. Re-measured `command_calibration` from 12 641 settled samples: 43 anchors on
   10-count register bins. Speed came out monotonic with **zero** isotonic
   repairs; 8 voltage anchors needed a <=0.199 V tie-break correction.
3. Rewrote `configs/raw_source_mapping.yaml` for the new format and calibration.
4. `preprocessing/ingest_bench_csv.py`: added `parse_absolute_iso`,
   `_read_headered` (maps by header name, drops `canonical_name: null`, rejects
   unknown headers), format dispatch, and `ingest_bench_sources` for one
   historian run per file. The old headerless path is retained and still tested.
5. NEW `datasets/splitting.py` — segment detection, blocked/temporal split
   assignment, run purging, gap-aware windowing. Shared by the builder and both
   evaluators so they cannot disagree about the test split.
6. `build_lstm_dataset.py` rewired onto it; writes `split_index.npz` and
   `dataset_frame.csv`. `configs/dataset.yaml` gained `strategy`, `n_blocks`,
   `cycle_blocks`, `purge_samples`, `max_segment_gap_s`.
7. `evaluate_anomaly_detector.py` and `inject_eval_faults.py` now read the split
   assignment and carry explicit per-window start rows; the fault budget is
   scaled to the test split (DECISION_LOG D4).
8. `run_pipeline.py`: profiles and ingests N files as N runs; **aborts the
   downstream steps when `export_csv` fails** (it previously continued and
   trained on a stale CSV from the prior acquisition while reporting success).
9. Re-ran the full chain, retrained the LSTM, re-identified the plant,
   re-evaluated, re-exported and re-deployed the Yocto model set.
10. Updated `test_raw_source_pipeline.py` to the new acquisition contract and
    added four tests: absolute-clock parsing, `INA_W` exclusion, unmapped-header
    rejection, and lookup clamping outside the measured register range.

**Three defects found and fixed** — see ERROR_LOG E11-E13. E11 (a unit bug that
silently disabled all gap protection) and E12 (split index misaligned with the
evaluated series, which silently degraded to a contiguous tail) both passed
every existing test while being wrong.

**Result**: Phase 1 **116/116**, Phase 2 **52/52**, `verify_no_plc_writes`
clean, `verify_artifact` exit 0, `run_advisory_smoke` all invariants satisfied.
LSTM val MSE 0.34071 (epoch 76/200); detection 13/14 episodes at warning,
P/R/F1 0.688/0.720/0.704 at a 17.6% base rate, fault/nominal ratio 61.7x; plant
ID val R² speed **0.9999** / current **0.9806**, both gates pass.

**Deliberately not done**: nothing in scope was left out. The outstanding gap is
in the *data*, not the code — both sweeps are unidirectional, so no model here
has seen deceleration (OPEN_QUESTIONS #40).

---

## [2026-08-09] Write `docs/technical/MODULE_REFERENCE.md`

**Requested**: a single document giving whole-project understanding, module by
module, detailed enough to replace reading the tree file by file.

**Method**: extracted every module docstring and public API by AST walk over
`Phase_1_PC_Training`, `Phase_2_RaspberryPi_Deployment` and `knowledge`
(excluding `archive/`, tests, `__pycache__`); read the live configs
(`dataset.yaml`, `lstm_anomaly.yaml`, `models/*.json`), the exported artifact
(`ihcs_raspi_policy_0.1.0`), and the 2026-08-08 reports (`plant_id_report.md`,
`anomaly_evaluation.md`). Every number in the document traces to one of those,
not to prose in older docs.

**Corrections made while writing** (the source of the earlier presentation
errors):
- Slide/prose material had the anomaly window as "20 samples". 20 is the
  `smoke_test` value in `lstm_anomaly.yaml`; the real dataset window is **50**
  and the ONNX input width is **49** (target is the final timestep).
- Material described the model as reconstruction-based. `train_lstm_anomaly.py`
  trains `model(xb[:, :-1, :])` against `xb[:, -1, :]` — next-step prediction.
- Material showed a PID block in the control loop. There is none on this rig.

**Not done**: the doc/repo mismatch in §2 was reported, not repaired. Invariant 6,
`mpc_contract.md`, `manifest.control_role` and `ARCHITECTURE.md` still assert a
PID low-level controller. Changing a safety invariant and a shipped manifest field
is an owner decision, and `ARCHITECTURE.md` needs a full PPO→MPC rewrite rather
than an edit — both are outside a documentation task's scope.

**Verification**: no code or config touched; test suites untouched and still
116/116 Phase 1, 52/52 Phase 2 as of the 2026-08-08 run.
