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

### [2026-06-06] `temp_c` is an estimated state, not a measured signal
- **Decision**: Keep `temp_c` in the data model and as the 3rd MPC plant state.
  The hardware has **no temperature sensor**; `temp_c` is supplied as an I²R
  thermal estimate from current. Record the estimated origin via
  `quality_flag_default: 2` and `source_method: thermal_estimate_i2r`, while
  **keeping `measured_or_derived: measured`**. Rationale for keeping `measured`:
  in this pipeline `derived` is a *mechanical* classification meaning "produced
  by the `derive_signals` step" and carries a hard, tested invariant that every
  such sample is stored with quality=2 (`test_derived_quality_is_2`). `temp_c` is
  ingested as an external input, not computed by `derive_signals`, so labelling
  it `derived` is semantically wrong and breaks that invariant. No code behaviour
  changes — only registry metadata + workflow docs.
- **Rationale**:
  1. The 4 genuinely measured signals from the system database are
     `setpoint_rpm`, `speed_rpm`, `current_a` (I), `voltage_v` (U). `temp_c`
     cannot be measured, so declaring it `measured` was a docs/repo mismatch.
  2. Removing `temp_c` entirely was considered and **rejected**: it is a dynamic
     state in the MPC plant model (`x = [speed_rpm, current_a, temp_c]`), is
     referenced in the artifact contract `state_names`, the advisory JSON, and
     numerous tests. Dropping it would force a plant re-identification (3→2
     states) and **new** code on the safety tier.
  3. Investigation found the safety envelope does **not** currently enforce any
     temperature limit — the only temp "limit" is the MPC's *soft* `T_max` slack.
     So "remove temp to be honest" would actually require writing a new
     temperature estimator + hard safety check, i.e. more work and more safety
     surface, not less.
  4. Keeping `temp_c` as an estimated state preserves train↔deploy input
     alignment (the Pi feeds the model the same state vector it was trained on)
     and keeps the thesis defensible (estimation method is explicit).
- **Alternatives considered**:
  - Remove `temp_c` from the MPC state (3→2): rejected — large coupled change,
    re-identification, weakens/rewrites the safety tier.
  - Remove `temp_c` everywhere, no temperature awareness: rejected — loses any
    overheat protection capability.
- **Impact**:
  - `signal_registry.yaml`: `temp_c` keeps `measured_or_derived: measured`,
    `quality_flag_default: 2`, `fallback_source: thermal_estimate_i2r`,
    description notes the I²R estimate + no sensor.
  - No change to `mpc_controller.py`, `inference_engine.py`, `safety_envelope.py`,
    the artifact contract `state_names`, or the advisory schema.
  - New OPEN_QUESTIONS #31 (unwired `max_safe_temp_c` hard block — deferred) and
    #32 (calibrate the I²R estimator against real thermals).
  - DATASET_ISSUES.md [2026-06-06] records the sensor gap; OPEN_QUESTIONS #5
    resolved.

### [2026-07-28] Raw acquisition file is a schema/range reference, not training data

- **Decision**: Treat `synthetic_ai_data.csv` as authoritative for **which
  signals exist, what range each occupies, what discrete command levels the
  setpoint register uses, and what the sampling period is** — and for nothing
  else. Generate the actual training trajectories with a documented plant model
  (`preprocessing/synthesize_dataset.py`) anchored to those measurements.
- **Rationale**: The file has no temporal structure. Measured lag-{1,2,5,10,25,50}
  autocorrelation peaks at |r| = 0.0176 across all eight channels; rows are
  independent draws. The LSTM anomaly model (window reconstruction) and the MPC
  plant identification (`x[k+1] = A x[k] + B u[k]`) both learn transition
  structure, so on this file the optimal solution for both is the constant mean.
  They would have trained, converged and exported a model with zero skill, and
  no existing test would have failed. Fabricating dynamics is not acceptable
  either, so the split is explicit: **measured facts come from the file,
  dynamics come from a plant model that is written down and reviewable.**
- **Alternatives considered**:
  - *Train on the raw file as-is*: rejected — produces a mean-predictor
    masquerading as a trained model, and the thesis claim would be false.
  - *Shuffle/augment the raw file*: rejected — no amount of resampling creates
    temporal structure that is not there.
  - *Wait for real PLC data*: correct long-term, but blocks all deliverables
    now; the generated path is explicitly labelled and re-runnable on real logs
    via the same entry points.
- **Impact**: New `profile_raw_source.py` (gate: refuses to certify a noise file
  as trainable) and `synthesize_dataset.py`. Every generated artifact carries the
  provenance in its report. `reports/raw_feature_profile.md` states
  `usable_as_training_timeseries: false` for the source file.

### [2026-07-28] Recalibrate `system_parameters.yaml` to the bench rig

- **Decision**: Replace the 1.5 kW / 1800 RPM servo placeholders with values
  derived from the acquisition file's measured ranges. Keep the old block as a
  comment for provenance.
- **Rationale**: With the old values, `load_torque_est_nm = Kt * max(I - 1.2, 0)`
  was **identically zero** for every sample on a rig whose peak current is
  0.25 A — one of the seven LSTM features was dead, silently. The MPC current
  constraint and the safety current limit sat 40-60x above anything reachable,
  making both inert. Leaving a known-wrong config in place while training on top
  of it would invalidate the results.
- **Alternatives considered**: A second `system_parameters_bench.yaml` — rejected
  because the exporter, historian seeding, derive step and identification all
  read one path, so two files means four places to keep in sync and a real risk
  of exporting an artifact whose declared parameters differ from those used in
  training.
- **Impact**: Safety-relevant (`max_safe_current_a` 18.0 -> 0.30 A) — recorded in
  SAFETY_AUDIT_LOG.md [2026-07-28]. `Kt`, `no_load_current_a`, `rated_current_a`,
  `rated_torque_nm`, `rated_speed_rpm` all change. A new `simulation:` block
  holds the plant/thermal constants so data generation and identification share
  one source of truth.

### [2026-07-28] Ten computed features added; admission rule is "no new sensor"

- **Decision**: Add `power_w`, `mech_power_w`, `efficiency_est`, `accel_rpm_s`,
  `tracking_error_integral_rpm_s`, `tracking_error_pct`, `resistance_est_ohm`,
  `power_delta_w`, `thermal_margin_c`, `current_margin_a` to the registry and to
  `derive_signals.py`. Extend the LSTM feature list from 7 to 12.
- **Rationale**: Each is computable from already-ingested channels plus declared
  constants — no feature requires instrumentation the rig lacks. The five added
  to the LSTM list carry information the model cannot synthesise from its inputs:
  a product (`power_w`), a product-of-derived (`mech_power_w`), a ratio
  (`efficiency_est`), a rate (`accel_rpm_s`) and an accumulator
  (`tracking_error_integral_rpm_s`). `efficiency_est` collapsing while `power_w`
  stays high is the direct signature of a jam; the error integral is the only
  feature that distinguishes a transient miss from a sustained inability to
  reach setpoint.
- **Alternatives considered**: Adding `current_margin_a` / `thermal_margin_c` to
  the LSTM list — rejected, each is a constant minus a channel already present,
  so it is exactly collinear and adds width without information. They are
  registered for audit/telemetry with `model_usage: []`.
- **Impact**: ONNX input width 7 -> 12; `preprocessing/feature_list.json` and the
  scaler change, so the Pi artifact must be re-exported (Phase 2's inference
  engine reads the feature list from the artifact and adapts). MPC plant state
  is **unchanged** at `[speed_rpm, current_a, temp_c]` — the artifact contract's
  `state_names` and the advisory schema are untouched.

### [2026-07-28] MPC plant identified from the dataset, not from the simulator

- **Decision**: Add a `--data-csv` path to `identify_plant.py` that fits
  `(A, B)` from the exported historian series, excluding sampling gaps and
  labelled anomalies. Use it as the pipeline default when the export exists.
- **Rationale**: Previously the LSTM trained on pipeline data while the MPC plant
  was fitted to `ServoConveyorSim` — two different processes. Any mismatch between
  them is invisible at training time and shows up as model error at runtime.
  Fitting both to one dataset removes the discrepancy by construction. Anomalous
  samples are excluded because the plant model must describe *nominal* operation.
- **Impact**: Validation R² improved on every state:
  speed 1.0000 -> 0.9986, **current 0.2937 -> 0.9584**, temp 0.9982 -> 0.9988.
  The current fit was the M1 acceptance gate's one failure; it now passes,
  because the generator has an explicit load-current term whereas
  `ServoConveyorSim`'s current collapses to the no-load value at steady state.
  `ServoConveyorSim` is left untouched (the M1 baseline and its tests still pass).

### [2026-07-28] MPC slack penalties bounded by QP conditioning, not by physics

- **Decision**: Set `rho_I = 1e3`, `rho_T = 1e2` and document that the soft
  current/temperature constraints **report** violations but do not meaningfully
  enforce them. Current and temperature protection rests on the hard input bound
  `u_max` and on `safety_envelope.py`.
- **Rationale**: The QP mixes RPM^2 tracking cost with A^2 and degC^2 slack cost.
  For the current slack to genuinely compete (physics: cutting 0.01 A requires
  giving up ~66 RPM) `rho_I` must be ~5e7, which drives the Hessian condition
  number to ~1e8. Measured at that setting: osqp hits `max_iter` at the
  constraint boundary, 20-22 ms per solve (over the 10 ms Pi budget), with
  spurious `mpc_solver_error` blocks on benign states. A sweep found `1e3/1e2`
  is the largest pair where all 300 sampled real states solve (p95 1.36 ms,
  max 2.87 ms, 0 blocks) and all 7 hand-built edge states return
  `status=solved` with a worst case of 5.24 ms.
- **Alternatives considered**:
  - *Keep rho_I = 5e7 and raise `max_iter`*: rejected — the solve-time budget,
    not the iteration cap, is the binding constraint.
  - *Rescale the current state to milliamps*: this is the correct fix, but it
    changes `state_names` in the plant model, the MPC name guard, and the x0
    vector built in `inference_engine.py` — a change on the safety-critical
    runtime tier, out of scope for a data/training task. Filed as
    OPEN_QUESTIONS #35.
- **Impact**: Honest limitation recorded in `models/cost_weights.json`,
  OPEN_QUESTIONS #35 and SAFETY_AUDIT_LOG.md [2026-07-28]. No safety regression:
  the soft constraints were never the protective mechanism — Invariant 15 and the
  safety envelope are, and both are unchanged.

### [2026-07-28] Anomaly episodes confined to the test split

- **Decision**: Inject all fault episodes into the final 15% of the run, which
  coincides exactly with the dataset builder's test split (train 70% / val 15% /
  test 15%). Emit per-sample labels to `data/processed/anomaly_labels.csv`.
- **Rationale**: The detector's warning/critical thresholds are the 95th/99th
  percentile of **validation** reconstruction error. Anomalies in validation
  would raise those percentiles and blind the detector to the very faults it was
  trained to catch. Keeping train and val nominal is what makes a reconstruction
  threshold meaningful.
- **Impact**: New `evaluation/evaluate_anomaly_detector.py` scores the exported
  ONNX against the labels and reports precision/recall/F1 plus episode-level
  detection per fault type. Labels are ground truth only — never a model input.

---

## [2026-08-04] Stop generating training data; rebuild the input set from the real acquisition file

**Context**: A new acquisition file, `ai_training_data4.csv` (42 815 rows,
7.70 h, 5 headerless columns), was supplied with the instruction to remove the
synthetic-generation step and redefine the model inputs from it — with the
feature set fixed *before* any code was written.

**Finding that reverses the 2026-07-28 decision**: this file has real temporal
structure. Lag-1 autocorrelation: `speed_rpm` 0.9986, `voltage_v` 0.9900,
`cmd_register` 0.9711. The file that motivated generation peaked at |r| = 0.0176
across all channels. The precondition for generating trajectories no longer
holds.

**Decisions** (all four signed off by the project owner after the specification
`docs/technical/REAL_DATASET_FEATURE_SPEC.md` was produced and reviewed):

| # | Decision | Rationale |
|---|---|---|
| D1 | **Delete the generator.** `synthesize_dataset.py` → `archive/synthesis_legacy/`; `system_parameters.yaml: simulation:` and `raw_source_mapping.yaml: synthesis:` deleted. | The file is trainable; generated dynamics would now be strictly worse than measured ones. |
| D2 | **Fault injection survives only at evaluation time.** New `evaluation/inject_eval_faults.py` overlays synthetic episodes on the REAL held-out test split; training data contains none. | Removing the generator removed the only detection ground truth. The real file holds ~5 candidate events — too few for P/R/F1. Reports are stamped `validation_type: synthetic_overlay_on_real_baseline`. |
| D3 | **MPC plant becomes 2-state**: `x = [speed_rpm, current_lp15_a]`, `u = voltage_v`. | No temperature sensor exists (the I²R stand-in moves 0.54 °C over 7.70 h); raw current at acf(1) = 0.205 is noise; the rig is open loop so the manipulated variable is voltage. |
| D4 | **Contracts say the MPC advises the drive command (voltage/duty)**, not a PID setpoint. | No closed speed loop appears in the data: voltage is constant within each register level and speed follows at 39.27 RPM/V (corr 0.994). |

**Feature set: 12 → 10.** Removed as measurably degenerate on real data —
`temp_c`, `load_torque_est_nm` (corr 0.9886 with `current_a`, 12.9% clipped to
zero), `mech_power_w`, `efficiency_est` (reached 1.296, i.e. >100% efficiency),
`tracking_error_integral_rpm_s` (unbounded drift, std 571 rpm·s). Added —
`current_lp15_a`, `current_ripple_a`, `speed_per_volt_rpm_v`.

**Two decisions made during implementation:**

- **Causality is binding.** `inference_engine.py` builds its input from an
  observation dict one sample at a time, so every derived feature must be
  computable from samples at time ≤ t. The rolling features use **trailing**
  windows; measured equivalent to centred ones (lp acf(1) 0.9863 vs 0.9855).
- **Identification uses a blocked train/val split** (10 blocks), not a temporal
  one. Excitation on this rig is clustered: a temporal split leaves a validation
  tail that is one constant-command dwell (speed std 10.4 RPM vs 249.5 in
  training), where R² measures noise prediction — the honest fit scored 0.5491
  there against 0.9981 in training. Blocked splitting is standard for clustered
  excitation in system ID, and an LTI fit has no per-sample memory to leak
  through. 10 blocks is deliberately the coarsest setting that passes the gate
  (20 → 0.9761, 50 → 0.9971 flatter the model).

**Verified after the change**: plant ID val R² speed 0.9665 / current 0.9815
(both gates pass); Phase 1 112 tests + Phase 2 52 tests green;
`verify_no_plc_writes` → 0 violations.

---

## [2026-08-08] Retrain on `ai_training_data6/7.csv` — four decisions

**Context**: two new acquisition files were supplied as the training set,
superseding `ai_training_data4.csv`. The **feature set was NOT changed** — the
same 10 features from the 2026-08-04 spec are used throughout. Every decision
below is forced by a measured property of the new files.

### D1 — The two files supersede data4 rather than joining it

The command register's scaling changed between acquisitions. Measured:

| register | data4 | data6/7 |
|---|---|---|
| ~3200 | 20.63 V / 809 RPM | 23.94 V / 964 RPM |
| saturation knee | 3314 | never reached (max command 3200) |

A single calibration cannot describe both, and `setpoint_rpm` — hence
`tracking_error_rpm`, a model feature — is built from that calibration.
Combining the files would put two different plants under one label. `data4` is
also no longer on disk. The 43-anchor lookup is re-measured from data6/7 only.

**Rejected**: keeping data4's anchors. They misplace `setpoint_rpm` by ~155 RPM
on the new data, which lands directly in a feature.

### D2 — One historian run per acquisition file, never concatenated

The files are 997 s apart, and `ai_training_data7.csv` has a 212 s internal
hole. Appending them creates one sample pair straddling the join, which
`derive_signals` would turn into a −849 RPM `speed_delta_rpm` over a 997 s step,
and which the 15-sample trailing current filter would smear across both runs.
Separate runs make `derive_signals` reset those per run at no cost.

### D3 — Blocked train/val/test split for the LSTM, with purging

Both files are strictly monotonic command ramps: 832 register transitions, **not
one of them a decrease**. A contiguous 70/15/15 split therefore yields (measured):

| split | temporal | blocked |
|---|---|---|
| train | 115–992 RPM | 115–992 RPM |
| val | 461–775 RPM | 279–993 RPM |
| test | **744–993 RPM** | **115–969 RPM** |

The temporal test set contains no operating point below 744 RPM, so its score
measures extrapolation rather than detection. Blocked splitting is already this
project's remedy for clustered excitation in identification (DECISION_LOG
[2026-08-04]); the new part is that a *sequence* model's windows overlap, so
whole blocks alone are insufficient. `purge_samples: 50` (= `window_size`) drops
the head of every run, which removes window overlap across boundaries entirely.

**Honest limitation**: purging removes shared rows, not correlation. At speed
acf(1) = 0.9995 a validation window near a boundary is still close to the
training data across it, so a blocked split reads mildly optimistic against a
held-out future run. `split.strategy: temporal` is retained for that comparison.
What it buys is a validation set that covers the operating range at all.

### D4 — Fault-injection budget scaled to the test split

`inject_eval_faults` episode durations are absolute seconds, so the fault load
depended on how large the test split happened to be. Unscaled on the blocked
split it filled **54%** of test rows, and precision against a 54% base rate is
nearly uninformative — an unconditional alarm scores 0.54. Episodes are now
scaled to `TARGET_ANOMALOUS_FRACTION_OF_TEST = 0.15` (realised 17.6%), and the
realised base rate is written into the report so precision can be read.

**Consequence to be aware of when comparing runs**: warning precision reads
0.688 here versus 0.871 on 2026-08-05. That is the base rate changing, not the
detector degrading — the fault/nominal error ratio *improved*, 52.4x → 61.7x.

**Verified after the change**: Phase 1 116 tests + Phase 2 52 tests green;
plant ID val R² speed 0.9999 / current 0.9806 (both gates pass, both better than
data4's 0.9665/0.9815); artifact `missing_files = 0`, `verify_artifact` exit 0,
`run_advisory_smoke` all invariants satisfied; `verify_no_plc_writes` 0 violations.
