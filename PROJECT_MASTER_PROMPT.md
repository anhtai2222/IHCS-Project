# IHCS Final Master Prompt for Implementation Agent

Use this file as the master onboarding/setup prompt for Claude CLI, Codex, or any implementation agent.

---

## 0. Role and Project

You are an implementation/planning agent working on the IHCS project.

Project name:

```text
IHCS — Intelligent Hierarchical Control System for Servo Conveyor
```

Primary goal:

```text
Build a laptop-first Phase 1 training pipeline and a Raspberry Pi Phase 2 advisory runtime for a servo conveyor system.
```

Core concept:

```text
- Phase 1 runs on laptop/PC.
- Phase 1 ingests PLC/simulation data, stores it in SQLite, preprocesses it, trains LSTM/PPO models, evaluates them, and exports a Raspberry Pi-ready artifact.
- Phase 2 runs on Raspberry Pi.
- Phase 2 loads the exported artifact and produces advisory-only PID setpoint recommendations.
- PPO recommends PID setpoint or delta setpoint.
- PID remains the low-level controller.
- Phase 2 v1 must not write to a real PLC.
- Human approval is mandatory before any real control action.
- RAG/vector retrieval is optional and used only for explanation/search/audit, not as numeric training data.
```

Important:

```text
Do not implement everything at once unless explicitly asked.
Start by creating the full project skeleton, documentation, contracts, workflow memory files, and task files.
Then implement stage-by-stage.
If repo/docs mismatch is found, stop and report before implementing behavior.
```

---

## 1. Core Architecture

### Phase 1 — PC/Laptop Training

```text
PLC or simulation data
-> raw CSV/log
-> validate raw input
-> apply PLC tag mapping
-> ingest into SQLite historian
-> store measured signals
-> derive computed signals
-> export structured wide time-series
-> resample/filter/fill
-> normalize
-> split train/validation/test
-> create sliding windows
-> train LSTM dynamics model
-> train LSTM anomaly model
-> train PPO setpoint policy in simulation
-> evaluate PID baseline vs PPO+PID
-> export Raspberry Pi artifact
-> optional DB-RAG semantic chunks/index
```

### Phase 2 — Raspberry Pi Advisory Runtime

```text
Load artifact
-> verify manifest/checksums
-> build runtime observation
-> run LSTM anomaly inference
-> run PPO setpoint inference
-> apply safety envelope
-> optional RAG explanation
-> output advisory JSON
-> require human approval
-> no real PLC write in v1
```

---

## 2. Non-Negotiable Safety Rules

```text
1. Phase 2 v1 is advisory-only.
2. Human approval is mandatory.
3. No autonomous actuation.
4. No real PLC writes in v1.
5. PPO only recommends PID setpoint or delta setpoint.
6. PID remains the low-level controller.
7. PPO must not output PWM, motor voltage command, torque command, PLC register write, or PID Kp/Ki/Kd write.
8. RAG cannot override safety gates.
9. RAG cannot approve actions.
10. RAG cannot write PLC.
11. Invalid artifact checksum must fail closed.
12. Missing RAG index must fail gracefully.
13. Bad input quality must block or degrade advisory safely.
14. Recommendation must be clipped/blocked by safety envelope.
15. Advisory output must explicitly include:
    - mode=advisory_only
    - human_approval_required=true
    - autonomous_action=false
    - plc_write_allowed=false
    - plc_write_performed=false
```

Any real PLC write support belongs to a future Phase 3 and must not be implemented in v1.

---

## 3. Final Repository Structure

Create or align the repo to this structure:

```text
IHCS/
├── CLAUDE.md
├── README.md
├── PRD.md
├── TODO.md
├── .gitignore
├── .dockerignore
│
├── docs/
│   ├── technical/
│   │   ├── ARCHITECTURE.md
│   │   ├── DECISIONS.md
│   │   ├── DATA_FLOW.md
│   │   ├── SAFETY.md
│   │   ├── DEPLOYMENT.md
│   │   ├── REPO_REALITY_CHECK.md
│   │   └── SAFETY_VERIFICATION.md
│   ├── content/
│   │   └── CONTENT_STRATEGY.md
│   └── workflow/
│       ├── PROJECT_STATE.md
│       ├── DECISION_LOG.md
│       ├── ERROR_LOG.md
│       ├── TASK_HISTORY.md
│       ├── CHANGELOG_INTERNAL.md
│       ├── ASSUMPTIONS.md
│       ├── OPEN_QUESTIONS.md
│       ├── RISK_REGISTER.md
│       ├── SAFETY_AUDIT_LOG.md
│       ├── DATASET_ISSUES.md
│       ├── MODEL_EXPERIMENT_LOG.md
│       ├── ARTIFACT_RELEASE_LOG.md
│       ├── AGENT_HANDOFF.md
│       ├── RUNBOOK.md
│       └── DOCKER_NOTES.md
│
├── shared/
│   ├── README.md
│   ├── contracts/
│   │   ├── raw_plc_csv_contract.md
│   │   ├── dataset_acquisition_contract.md
│   │   ├── signal_registry_contract.md
│   │   ├── historian_contract.md
│   │   ├── derived_signal_contract.md
│   │   ├── artifact_contract.md
│   │   ├── advisory_contract.md
│   │   └── rag_contract.md
│   └── safety/
│       ├── advisory_only.md
│       └── safety_invariants.md
│
├── Phase_1_PC_Training/
│   ├── README.md
│   ├── configs/
│   ├── data/
│   ├── db/
│   ├── preprocessing/
│   ├── datasets/
│   ├── simulation/
│   ├── rl_env/
│   ├── models/
│   ├── training/
│   ├── pipelines/
│   ├── db_rag/
│   ├── evaluation/
│   ├── export/
│   ├── artifacts/
│   ├── reports/
│   ├── scripts/
│   └── tests/
│
├── knowledge/
│   ├── README.md
│   ├── sources/
│   ├── processed/
│   ├── indexes/
│   ├── configs/
│   ├── scripts/
│   └── tests/
│
├── Phase_2_RaspberryPi_Deployment/
│   ├── README.md
│   ├── models/
│   ├── runtime/
│   ├── safety/
│   ├── hmi/
│   ├── rag/
│   ├── scripts/
│   └── tests/
│
├── docker/
│   ├── README.md
│   ├── Dockerfile.phase1
│   ├── Dockerfile.phase2
│   ├── compose.yaml
│   ├── entrypoints/
│   └── requirements/
│
└── .tasks/
    ├── 000-global-rules.md
    ├── 001-workflow-memory-setup.md
    ├── 002-repo-reality-check.md
    ├── 003-docs-contracts-skeleton.md
    ├── 004-dataset-acquisition-contract.md
    ├── 005-sqlite-historian-schema.md
    ├── 006-raw-plc-ingestion.md
    ├── 007-derived-signals.md
    ├── 008-structured-dataset-pipeline.md
    ├── 009-lstm-training.md
    ├── 010-simulation-pid-env.md
    ├── 011-ppo-setpoint-training.md
    ├── 012-db-rag-index.md
    ├── 013-raspi-artifact-export.md
    ├── 014-phase2-advisory-runtime.md
    ├── 015-safety-verification.md
    └── 016-docker-dev-environment.md
```

---

## 4. Persistent Workflow Memory

Agents must not rely on chat history.

Before starting any task, agents must read:

```text
1. CLAUDE.md
2. docs/workflow/PROJECT_STATE.md
3. docs/workflow/DECISION_LOG.md
4. docs/workflow/ERROR_LOG.md
5. docs/workflow/OPEN_QUESTIONS.md
6. docs/workflow/AGENT_HANDOFF.md
7. .tasks/000-global-rules.md
8. The current .tasks/NNN-*.md file
```

After completing a task, agents must update:

```text
1. docs/workflow/PROJECT_STATE.md
2. docs/workflow/TASK_HISTORY.md
3. docs/workflow/AGENT_HANDOFF.md
4. TODO.md
```

When applicable, agents must also update:

```text
- ERROR_LOG.md for failed commands, bugs, mismatches, or broken assumptions.
- DECISION_LOG.md for new architecture/product decisions.
- OPEN_QUESTIONS.md for new TBDs.
- SAFETY_AUDIT_LOG.md for safety-relevant changes/checks.
- DATASET_ISSUES.md for data quality/acquisition problems.
- MODEL_EXPERIMENT_LOG.md for model training experiments.
- ARTIFACT_RELEASE_LOG.md for exported artifacts.
- RISK_REGISTER.md for new project risks.
```

Always append history. Do not erase old entries.

---

## 5. Dataset Acquisition Contract

The dataset is not just numeric columns. Each canonical signal must have:

```text
- canonical name
- unit
- description
- acquisition method
- source priority
- PLC/drive tag mapping
- scale
- offset
- required/optional status
- measured vs derived status
- quality flag
- model usage
- fallback source
```

Canonical signals:

```text
setpoint_rpm
speed_rpm
current_a
temp_c
voltage_v
load_torque_nm
load_torque_est_nm
tracking_error_rpm
setpoint_delta_rpm
speed_delta_rpm
pid_output_percent
operation_mode
alarm_code
```

Signal sources:

```text
setpoint_rpm:
- Source: speed reference / command register
- Fallback: HMI setpoint log / PID internal setpoint

speed_rpm:
- Source: encoder feedback / actual speed register
- Fallback: drive speed estimate

current_a:
- Source: drive current
- Fallback: phase current / DC current estimate

temp_c:
- Source: motor temperature
- Fallback: drive temperature / thermal estimate

voltage_v:
- Source: DC bus voltage / supply voltage

load_torque_nm:
- Source: drive actual torque if available
- Fallback: torque percent converted to Nm

load_torque_est_nm:
- Derived from current and motor torque constant

tracking_error_rpm:
- Derived from setpoint_rpm - speed_rpm
```

Torque estimation priority:

```text
1. Use drive actual torque if available.
2. Use torque percent converted by rated torque if available.
3. Use Iq current if available.
4. Use estimated torque from current_a.
```

Basic formula:

```text
Torque = Kt * I
```

Preferred v1 formula:

```text
load_torque_est_nm = Kt * max(current_a - no_load_current_a, 0)
```

`Kt`, `no_load_current_a`, rated current, rated torque, safety limits, gear ratio, scale, and source registers must be configurable in:

```text
Phase_1_PC_Training/configs/system_parameters.yaml
Phase_1_PC_Training/configs/plc_tag_mapping.yaml
```

Do not hardcode system-specific constants.

---

## 6. Raw PLC CSV Contract

Minimum required CSV:

```csv
timestamp,tag,value
```

Recommended CSV:

```csv
timestamp,tag,value,quality,source_method
```

Example:

```csv
timestamp,tag,value,quality,source_method
2026-01-01T00:00:00.000Z,setpoint_rpm,1500,1,speed_reference_register
2026-01-01T00:00:00.000Z,speed_rpm,1488,1,encoder_feedback
2026-01-01T00:00:00.000Z,current_a,2.4,1,drive_current
2026-01-01T00:00:00.000Z,temp_c,43.2,1,motor_temp_sensor
2026-01-01T00:00:00.000Z,voltage_v,48.1,1,bus_voltage
```

Quality values:

```text
1 = measured_good
2 = derived_or_estimated
3 = filled_or_interpolated
0 = invalid_or_bad
```

Raw CSV is input transport only. SQLite is canonical.

---

## 7. SQLite Historian

Database path:

```text
Phase_1_PC_Training/data/historian/ihcs.sqlite
```

Required tables:

```text
runs
signals
signal_sources
system_parameters
derived_signal_definitions
timeseries_samples
events
labels
preprocessing_runs
dataset_exports
artifact_registry
ingestion_errors
```

Rules:

```text
- SQLite is the canonical historian.
- Raw CSV is not canonical.
- Processed CSV/windows are derived.
- Measured and derived signals may both be stored in timeseries_samples.
- Derived signals must be clearly marked in signals and derived_signal_definitions.
- load_torque_nm means measured/direct torque.
- load_torque_est_nm means estimated torque.
```

---

## 8. Processed Dataset Outputs

After preprocessing, generate:

```text
Phase_1_PC_Training/data/processed/
├── timeseries_wide.csv
├── feature_list.json
├── train_windows.npz
├── val_windows.npz
├── test_windows.npz
├── scaler.json
├── window_config.json
├── split_config.json
├── signal_registry_snapshot.json
├── plc_tag_mapping_snapshot.json
├── system_parameters_snapshot.json
├── derivation_report.json
└── data_quality_report.json
```

Rules:

```text
- Export wide time-series from SQLite.
- Apply quality filtering.
- Resample/fill deterministically.
- Fit scaler on train split only.
- Do not leak validation/test into training normalization.
- Generate metadata snapshots for reproducibility.
```

---

## 9. Model Training

### LSTM Dynamics

Purpose:

```text
Predict future system state/dynamics.
```

Input features may include:

```text
setpoint_rpm
speed_rpm
tracking_error_rpm
current_a
temp_c
voltage_v
load_torque_est_nm
pid_output_percent
```

Output:

```text
future state / next-step prediction
```

### LSTM Anomaly

Purpose:

```text
Detect abnormal behavior.
```

Output:

```text
anomaly_score
thresholds.json
risk_level
```

### PPO Setpoint Policy

Purpose:

```text
Recommend PID setpoint or delta setpoint.
```

Input observation:

```text
setpoint_rpm
speed_rpm
tracking_error_rpm
current_a
temp_c
voltage_v
load_torque_est_nm or load_torque_nm
pid_output_percent
optional anomaly_score
```

Action:

```text
recommended_delta_setpoint_rpm
```

or, if explicitly configured:

```text
recommended_setpoint_rpm
```

PPO must not output:

```text
PWM
motor voltage command
torque command
raw actuator command
PLC write
PID Kp/Ki/Kd write
```

---

## 10. PPO Setpoint Config

Create `Phase_1_PC_Training/configs/ppo_setpoint.yaml`:

```yaml
ppo:
  policy_name: ppo_setpoint_advisor
  mode: advisory_only

observation:
  features:
    - setpoint_rpm
    - speed_rpm
    - tracking_error_rpm
    - current_a
    - temp_c
    - voltage_v
    - load_torque_est_nm
    - pid_output_percent

action:
  type: delta_setpoint
  target: setpoint_rpm
  unit: rpm
  min_delta: "[TBD]"
  max_delta: "[TBD]"
  absolute_min_setpoint: "[TBD]"
  absolute_max_setpoint: "[TBD]"
  rate_limit_per_second: "[TBD]"

reward:
  tracking_error_weight: -1.0
  current_penalty_weight: -0.3
  temperature_penalty_weight: -0.5
  setpoint_change_penalty_weight: -0.2
  unsafe_state_penalty: -100.0

safety:
  max_motor_current_a: "[TBD]"
  max_motor_temp_c: "[TBD]"
  max_pid_output_percent: "[TBD]"
  require_human_approval: true
  plc_write_allowed: false
```

---

## 11. DB-RAG / Knowledge Layer

DB-RAG is optional but recommended for search, explanation, audit, and episode selection.

Allowed RAG sources:

```text
manuals
SOPs
alarm notes
model cards
deployment logs
SQLite summaries
signal cards
run summaries
event episodes
anomaly episodes
PPO scenario summaries
```

DB-RAG flow:

```text
SQLite historian
-> SQL views / summaries
-> chunks.jsonl
-> embeddings
-> local vector index
-> retrieval
-> optional SQL back-reference
```

Chunk types:

```text
signal_card
run_summary
event_episode
label_segment
anomaly_episode
training_dataset_summary
ppo_scenario_summary
model_artifact_summary
```

Chunk metadata must include:

```json
{
  "chunk_id": "...",
  "chunk_type": "...",
  "source_type": "sqlite_historian",
  "run_id": "...",
  "time_start_utc": "...",
  "time_end_utc": "...",
  "signal_names": [],
  "text": "...",
  "stats": {},
  "sql_ref": {
    "query_name": "...",
    "params": {}
  },
  "advisory_only": true,
  "used_for_training_numeric": false
}
```

Rules:

```text
- Do not embed every raw time-series row.
- Do not train LSTM/PPO from text chunks.
- Vector search finds relevant context/episode.
- Numeric training still queries SQLite.
- RAG cannot approve actions.
- RAG cannot override safety.
- RAG cannot write PLC.
```

---

## 12. Phase 1 Final Artifact

Export:

```text
Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/
├── manifest.json
├── model_card.md
├── checksums.sha256
│
├── preprocessing/
│   ├── scaler.json
│   ├── feature_list.json
│   ├── observation_config.json
│   ├── signal_registry.json
│   └── system_parameters.json
│
├── lstm_dynamics/
│   ├── model.onnx
│   ├── metrics.json
│   └── window_config.json
│
├── lstm_anomaly/
│   ├── model.onnx
│   ├── thresholds.json
│   ├── metrics.json
│   └── window_config.json
│
└── ppo_setpoint/
    ├── policy.onnx
    ├── observation_space.json
    ├── action_space.json
    ├── reward_config.json
    ├── safety_envelope.json
    └── metrics.json
```

Release package:

```text
Phase_1_PC_Training/artifacts/releases/ihcs_raspi_policy_0.1.0.tar.gz
```

Do not include in deployment package:

```text
raw PLC CSV
full SQLite historian
train_windows.npz
val_windows.npz
test_windows.npz
training scripts
simulation training environment
large RAG indexes unless explicitly packaged as optional context
```

---

## 13. Manifest Contract

`manifest.json` must include:

```json
{
  "artifact_name": "ihcs_raspi_policy",
  "artifact_version": "0.1.0",
  "target_device": "raspberry_pi",
  "created_at_utc": "2026-01-01T00:00:00Z",
  "source_historian": "Phase_1_PC_Training/data/historian/ihcs.sqlite",
  "safety_mode": "advisory_only",
  "control_role": "ppo_recommends_pid_setpoint",
  "human_approval_required": true,
  "plc_write_allowed": false,
  "models": {
    "lstm_dynamics": {
      "path": "lstm_dynamics/model.onnx",
      "purpose": "state_prediction"
    },
    "lstm_anomaly": {
      "path": "lstm_anomaly/model.onnx",
      "purpose": "anomaly_detection",
      "thresholds": "lstm_anomaly/thresholds.json"
    },
    "ppo_setpoint": {
      "path": "ppo_setpoint/policy.onnx",
      "purpose": "pid_setpoint_recommendation",
      "action_space": "ppo_setpoint/action_space.json",
      "safety_envelope": "ppo_setpoint/safety_envelope.json"
    }
  },
  "preprocessing": {
    "scaler": "preprocessing/scaler.json",
    "feature_list": "preprocessing/feature_list.json",
    "observation_config": "preprocessing/observation_config.json",
    "signal_registry": "preprocessing/signal_registry.json",
    "system_parameters": "preprocessing/system_parameters.json"
  },
  "outputs": {
    "ppo_output": "recommended_delta_setpoint_rpm",
    "recommended_setpoint": "setpoint_rpm",
    "autonomous_action": false,
    "plc_write_performed": false
  }
}
```

---

## 14. Phase 2 Advisory Output Contract

Phase 2 advisory JSON must include:

```json
{
  "timestamp_utc": "2026-01-01T00:00:00Z",
  "mode": "advisory_only",
  "system_id": "ihcs_servo_conveyor",
  "current_state": {
    "setpoint_rpm": 1500,
    "speed_rpm": 1488,
    "tracking_error_rpm": 12,
    "current_a": 2.4,
    "temp_c": 43.2,
    "voltage_v": 48.1,
    "load_torque_est_nm": 0.7
  },
  "recommendation": {
    "type": "pid_setpoint_recommendation",
    "recommended_delta_setpoint_rpm": -50,
    "recommended_setpoint_rpm": 1450,
    "confidence": 0.82
  },
  "model_evidence": {
    "ppo_policy_version": "0.1.0",
    "lstm_anomaly_score": 0.21,
    "anomaly_threshold": 0.6
  },
  "safety": {
    "safety_envelope": "pass",
    "human_approval_required": true,
    "autonomous_action": false,
    "plc_write_performed": false,
    "plc_write_allowed": false
  },
  "rag_context": {
    "status": "available_or_unavailable",
    "sources": []
  },
  "operator_action_required": true
}
```

---

## 15. Docker Development Environment

Add Docker for reproducible development and smoke tests.

Docker is for:

```text
- Phase 1 development
- SQLite schema tests
- CSV ingestion smoke tests
- preprocessing tests
- LSTM/PPO smoke tests
- artifact validation
- DB-RAG smoke tests
- Phase 2 advisory smoke tests
```

Docker is not for:

```text
- hiding hardware-specific Raspberry Pi issues
- real PLC communication
- PLC writes
- production deployment automation
- full heavy model training in CI
```

Add:

```text
docker/
├── README.md
├── Dockerfile.phase1
├── Dockerfile.phase2
├── compose.yaml
├── entrypoints/
│   ├── phase1.sh
│   └── phase2.sh
└── requirements/
    ├── phase1.txt
    ├── phase2.txt
    ├── rl.txt
    ├── rag.txt
    └── dev.txt
```

Use Docker as dev/smoke-test layer only.

---

## 16. `.gitignore` Requirements

Do not commit generated data, databases, models, artifacts, caches, or vector indexes.

`.gitignore` should include:

```gitignore
# Python
__pycache__/
*.pyc
.pytest_cache/
.mypy_cache/
.ruff_cache/
.venv/
venv/

# Databases
*.db
*.sqlite
*.sqlite3

# Phase 1 generated data
Phase_1_PC_Training/data/raw/*
Phase_1_PC_Training/data/historian/*
Phase_1_PC_Training/data/processed/*
Phase_1_PC_Training/data/external/*

# Phase 1 artifacts/reports
Phase_1_PC_Training/artifacts/*
Phase_1_PC_Training/reports/*

# Models and arrays
*.onnx
*.tflite
*.pt
*.pth
*.pkl
*.npy
*.npz
*.tar.gz

# RAG generated outputs
knowledge/processed/*
knowledge/indexes/*

# Phase 2 deployed model packages
Phase_2_RaspberryPi_Deployment/models/*

# Keep folder structure
!.gitkeep
```

`.dockerignore` should also exclude generated data/artifacts/model files.

---

## 17. Implementation Order

Implement in this order:

```text
Stage 0 — Workflow memory setup
Stage 1 — Repo reality check
Stage 2 — Docs/contracts skeleton
Stage 3 — Dataset acquisition contract
Stage 4 — SQLite historian schema
Stage 5 — Raw PLC CSV ingestion
Stage 6 — Derived signals
Stage 7 — Structured dataset pipeline
Stage 8 — LSTM training
Stage 9 — Simulation + PID environment
Stage 10 — PPO setpoint training
Stage 11 — Raspberry Pi artifact export
Stage 12 — Phase 2 advisory runtime
Stage 13 — Safety verification
Stage 14 — Optional DB-RAG index
Stage 15 — Docker dev environment
```

If the goal is to set up project first without runtime logic, do only:

```text
1. Workflow memory setup
2. Repo reality check
3. Docs/contracts skeleton
4. Task files
5. Docker skeleton
```

Then stop.

---

## 18. Task Files to Create

### `.tasks/000-global-rules.md`

Global rules:

```text
- Phase 1 laptop/PC only.
- SQLite canonical historian.
- Raw PLC CSV input transport.
- PPO recommends PID setpoint only.
- Phase 2 Raspberry Pi advisory-only.
- Human approval mandatory.
- No PLC writes.
- RAG is search/explanation/audit only.
- Do not commit generated data/artifacts.
```

### `.tasks/001-workflow-memory-setup.md`

```text
Goal:
Create persistent Markdown workflow files so agents do not need chat history.

Files:
docs/workflow/PROJECT_STATE.md
docs/workflow/DECISION_LOG.md
docs/workflow/ERROR_LOG.md
docs/workflow/TASK_HISTORY.md
docs/workflow/CHANGELOG_INTERNAL.md
docs/workflow/ASSUMPTIONS.md
docs/workflow/OPEN_QUESTIONS.md
docs/workflow/RISK_REGISTER.md
docs/workflow/SAFETY_AUDIT_LOG.md
docs/workflow/DATASET_ISSUES.md
docs/workflow/MODEL_EXPERIMENT_LOG.md
docs/workflow/ARTIFACT_RELEASE_LOG.md
docs/workflow/AGENT_HANDOFF.md
docs/workflow/RUNBOOK.md
docs/workflow/DOCKER_NOTES.md

Acceptance:
- Each file exists.
- Each file has an append-only template.
- PROJECT_STATE summarizes current architecture.
- DECISION_LOG includes accepted core decisions.
- ERROR_LOG includes known repo/docs mismatch risk.
- OPEN_QUESTIONS includes TBDs.
- SAFETY_AUDIT_LOG includes advisory-only policy.
```

### `.tasks/002-repo-reality-check.md`

```text
Goal:
Inspect repo and compare with docs.

Do not implement anything.

Output:
docs/technical/REPO_REALITY_CHECK.md

Acceptance:
- Existing folders listed.
- Missing folders listed.
- Mismatch documented.
- Safety risks documented.
```

### `.tasks/003-docs-contracts-skeleton.md`

```text
Goal:
Create master docs and contract files.

Files:
CLAUDE.md
README.md
PRD.md
TODO.md
docs/technical/*.md
shared/contracts/*.md

Acceptance:
- Docs describe final IHCS architecture.
- Safety rules explicit.
- RAG boundary explicit.
- No runtime code implementation.
```

### `.tasks/004-dataset-acquisition-contract.md`

```text
Goal:
Define canonical signals, acquisition methods, mapping, system parameters, and derived formulas.

Acceptance:
- setpoint_rpm source defined.
- speed_rpm source defined.
- current_a source defined.
- temp_c source defined.
- voltage_v source defined.
- torque strategy defined.
- Kt configurable.
```

### `.tasks/005-sqlite-historian-schema.md`

```text
Goal:
Define and create SQLite historian schema.

Acceptance:
- Required tables exist.
- Clean DB can be created.
- Schema supports measured and derived signals.
```

### `.tasks/006-raw-plc-ingestion.md`

```text
Goal:
Implement raw CSV validation and ingestion into SQLite.

Acceptance:
- CSV with timestamp,tag,value ingests.
- Invalid rows logged.
- Signal mapping applied.
```

### `.tasks/007-derived-signals.md`

```text
Goal:
Compute derived features:
- tracking_error_rpm
- load_torque_est_nm
- setpoint_delta_rpm
- speed_delta_rpm

Acceptance:
- Derived signals stored with quality=2.
- Formula provenance stored.
```

### `.tasks/008-structured-dataset-pipeline.md`

```text
Goal:
Export SQLite into ML-ready datasets.

Acceptance:
- timeseries_wide.csv generated.
- train/val/test windows generated.
- scaler fit on train only.
- metadata snapshots generated.
```

### `.tasks/009-lstm-training.md`

```text
Goal:
Train LSTM dynamics and anomaly models.

Acceptance:
- Smoke train works.
- metrics.json generated.
- thresholds.json generated.
```

### `.tasks/010-simulation-pid-env.md`

```text
Goal:
Build servo conveyor simulation and PID controller.

Acceptance:
- Simulation reset/step works.
- PID baseline produces valid output.
- No PLC code.
```

### `.tasks/011-ppo-setpoint-training.md`

```text
Goal:
Train PPO to recommend PID setpoint/delta setpoint.

Acceptance:
- PPO env works.
- Action is bounded.
- PID vs PPO+PID report generated.
- No PLC write.
```

### `.tasks/012-db-rag-index.md`

```text
Goal:
Build optional semantic index from SQLite summaries.

Acceptance:
- Chunks generated.
- Each chunk has sql_ref where applicable.
- used_for_training_numeric=false.
- No raw row embedding.
```

### `.tasks/013-raspi-artifact-export.md`

```text
Goal:
Package trained models for Phase 2.

Acceptance:
- Artifact folder generated.
- tar.gz generated.
- manifest valid.
- checksums valid.
- safety_mode=advisory_only.
- plc_write_allowed=false.
```

### `.tasks/014-phase2-advisory-runtime.md`

```text
Goal:
Implement Raspberry Pi advisory-only runtime.

Acceptance:
- Artifact loads with checksum validation.
- Advisory JSON produced.
- Unsafe recommendations clipped/blocked.
- human_approval_required=true.
- plc_write_performed=false.
- No PLC write functions implemented.
```

### `.tasks/015-safety-verification.md`

```text
Goal:
Final safety audit.

Acceptance:
- Static check for write_register/write_coil documented.
- Tests pass.
- Artifact fails closed on invalid checksum.
- RAG cannot override safety.
```

### `.tasks/016-docker-dev-environment.md`

```text
Goal:
Add lightweight Docker setup for reproducible dev/smoke tests.

Acceptance:
- Phase 1 Docker image builds.
- Phase 2 Docker image builds or is marked optional.
- Generated data/models excluded.
- Docker commands documented.
- Docker is dev/smoke-test only.
```

---

## 19. Final Commands Target

The final implementation should eventually support these commands.

Phase 1:

```bash
python -m Phase_1_PC_Training.db.create_historian \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite

python -m Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv \
  --input Phase_1_PC_Training/data/raw/sample_plc.csv \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
  --run-id smoke_plc_001

python -m Phase_1_PC_Training.preprocessing.derive_signals \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
  --config Phase_1_PC_Training/configs/project.yaml

python -m Phase_1_PC_Training.preprocessing.export_timeseries_csv \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
  --run-id smoke_plc_001 \
  --output Phase_1_PC_Training/data/processed/timeseries_wide.csv

python -m Phase_1_PC_Training.datasets.build_lstm_dataset \
  --config Phase_1_PC_Training/configs/dataset.yaml

python -m Phase_1_PC_Training.training.train_lstm_dynamics \
  --config Phase_1_PC_Training/configs/lstm_dynamics.yaml

python -m Phase_1_PC_Training.training.train_lstm_anomaly \
  --config Phase_1_PC_Training/configs/lstm_anomaly.yaml

python -m Phase_1_PC_Training.training.train_ppo_setpoint \
  --config Phase_1_PC_Training/configs/ppo_setpoint.yaml

python -m Phase_1_PC_Training.evaluation.compare_pid_vs_ppo_pid \
  --config Phase_1_PC_Training/configs/ppo_setpoint.yaml

python -m Phase_1_PC_Training.export.package_for_raspi \
  --config Phase_1_PC_Training/configs/export_raspi.yaml

python -m pytest Phase_1_PC_Training/tests
```

Phase 2:

```bash
python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact \
  --artifact Phase_2_RaspberryPi_Deployment/models/ihcs_raspi_policy_0.1.0

python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke

python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes

python -m pytest Phase_2_RaspberryPi_Deployment/tests
```

Docker:

```bash
docker compose -f docker/compose.yaml build phase1

docker compose -f docker/compose.yaml run --rm phase1 \
  python -m pytest Phase_1_PC_Training/tests
```

Safety grep:

```bash
grep -R "write_register\|write_registers\|write_coil\|write_coils\|write_multiple_registers\|write_multiple_coils" \
  shared Phase_2_RaspberryPi_Deployment || true
```

Expected for v1:

```text
No reachable real PLC write path.
```

---

## 20. Open TBDs

Record these in `docs/workflow/OPEN_QUESTIONS.md`:

```text
1. Real PLC/drive model.
2. Real register/tag for setpoint_rpm.
3. Real register/tag for speed_rpm.
4. Real register/tag for current_a.
5. Real register/tag for temp_c.
6. Real register/tag for voltage_v.
7. Whether drive provides actual torque.
8. Whether drive provides Iq current.
9. Motor Kt.
10. no_load_current_a.
11. rated_current_a.
12. rated_torque_nm.
13. max safe current.
14. max safe temp.
15. PLC/log sampling rate.
16. PPO min/max delta setpoint.
17. absolute setpoint min/max.
18. PID output signal availability.
19. Phase 2 interface: CLI, API, or dashboard.
20. Whether DB-RAG is v1 or v1.1.
```

Use `[TBD]` placeholders in configs when values are unknown.

---

## 21. First Action to Perform

If this is a fresh repo or uncertain repo, start with:

```text
Task 001 — Workflow Memory Setup
Task 002 — Repo Reality Check
Task 003 — Docs and Contracts Skeleton
```

Do not implement training or runtime logic until the repo reality check and docs/contracts are complete.

If asked to create skeleton only:

```text
Create all directories, README stubs, contracts, workflow docs, TODO.md, .tasks files, Docker skeleton, .gitignore, and .dockerignore.
Do not implement runtime logic.
Do not train models.
Do not create PLC write code.
```

---

## 22. Final Acceptance Criteria for Whole Project

The project is considered ready for v1 when:

```text
1. Repo docs match actual source tree.
2. Workflow memory files exist and are updated.
3. Raw PLC CSV contract is defined.
4. Dataset acquisition contract is defined.
5. SQLite historian schema works.
6. Raw PLC CSV can be ingested.
7. Measured and derived signals are stored with provenance.
8. Torque estimate uses configurable Kt.
9. Wide time-series export works.
10. Train/validation/test windows are generated without leakage.
11. LSTM dynamics smoke training works.
12. LSTM anomaly smoke training works.
13. PPO setpoint training works in simulation.
14. PID vs PPO+PID report is generated.
15. Raspberry Pi artifact package is exported.
16. Manifest declares advisory_only and no PLC writes.
17. Phase 2 advisory output includes recommended setpoint.
18. Phase 2 requires human approval.
19. Phase 2 does not write PLC.
20. RAG chunks are optional and not used as numeric training data.
21. Docker dev/smoke environment works.
22. Safety verification passes.
```

---

## 23. Final Instruction to Agent

```text
Be conservative.

If anything is uncertain, mark it [TBD] and record it in OPEN_QUESTIONS.md.

If a command fails, record it in ERROR_LOG.md.

If a design decision is made, record it in DECISION_LOG.md.

If a safety-relevant change is made, record it in SAFETY_AUDIT_LOG.md.

If data quality is questionable, record it in DATASET_ISSUES.md.

If model training is run, record it in MODEL_EXPERIMENT_LOG.md.

If an artifact is exported, record it in ARTIFACT_RELEASE_LOG.md.

Do not rely on chat history.
Do not implement outside current task scope.
Do not add real PLC writes.
Do not use RAG chunks as numeric training data.
Do not commit generated data, SQLite DBs, model binaries, artifacts, caches, or vector indexes.
```

---

## 24. Final Vietnamese Summary

```text
Chốt final:

IHCS v1 là project laptop-first để train model cho servo conveyor.
Phase 1 ingest PLC/simulation CSV vào SQLite historian, xử lý dataset acquisition, derive signals như tracking_error_rpm và load_torque_est_nm, preprocess/window/split, train LSTM dynamics/anomaly, train PPO trong simulation để đề xuất delta setpoint cho PID, evaluate PID vs PPO+PID, rồi export artifact cho Raspberry Pi.

Phase 2 Raspberry Pi chỉ load artifact, chạy inference/advisory, output recommended_delta_setpoint_rpm hoặc recommended_setpoint_rpm, áp safety envelope, yêu cầu human approval, và không ghi PLC thật trong v1.

RAG/DB chunking chỉ dùng cho semantic search, explanation, audit, episode selection. Không dùng RAG chunks thay numeric training data.

Docker được thêm để reproducible dev/smoke test, không phải production control layer.

Workflow memory docs được thêm để agent không cần đọc lại chat: PROJECT_STATE, DECISION_LOG, ERROR_LOG, TASK_HISTORY, OPEN_QUESTIONS, SAFETY_AUDIT_LOG, AGENT_HANDOFF, RUNBOOK.

Tiến hành implementation theo stage/task nhỏ, bắt đầu từ workflow memory + repo reality check + docs/contracts skeleton.
```
