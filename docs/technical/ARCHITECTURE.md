# ARCHITECTURE.md — IHCS System Architecture

## Overview
IHCS uses a two-phase architecture:
- **Phase 1** runs on a laptop/PC and produces a portable Raspberry Pi artifact.
- **Phase 2** runs on a Raspberry Pi and provides advisory-only recommendations.

---

## Phase 1 — PC/Laptop Training Pipeline

```
PLC or simulation data
 └─> raw CSV/log
      └─> validate raw input
           └─> apply PLC tag mapping
                └─> ingest into SQLite historian
                     ├─> store measured signals
                     └─> derive computed signals
                          └─> export structured wide time-series
                               └─> resample / filter / fill
                                    └─> normalize
                                         └─> split train / validation / test
                                              └─> create sliding windows
                                                   ├─> train LSTM dynamics model
                                                   ├─> train LSTM anomaly model
                                                   └─> train PPO setpoint policy (simulation)
                                                        └─> evaluate PID baseline vs PPO+PID
                                                             └─> export Raspberry Pi artifact
                                                                  └─> optional DB-RAG semantic chunks/index
```

### Key Components
| Component | Path | Purpose |
|-----------|------|---------|
| SQLite Historian | `Phase_1_PC_Training/data/historian/ihcs.sqlite` | Canonical time-series store |
| Signal Registry | `Phase_1_PC_Training/configs/signal_registry.yaml` | Canonical signal definitions |
| PLC Tag Mapping | `Phase_1_PC_Training/configs/plc_tag_mapping.yaml` | Maps PLC tags to canonical names |
| System Parameters | `Phase_1_PC_Training/configs/system_parameters.yaml` | Motor/drive constants |
| PPO Config | `Phase_1_PC_Training/configs/ppo_setpoint.yaml` | PPO training config |
| Artifact | `Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/` | Packaged models + metadata |

---

## Phase 2 — Raspberry Pi Advisory Runtime

```
Load artifact
 └─> verify manifest / checksums (fail closed if invalid)
      └─> build runtime observation
           ├─> run LSTM anomaly inference
           └─> run PPO setpoint inference
                └─> apply safety envelope (clip / block)
                     └─> optional RAG explanation
                          └─> output advisory JSON
                               └─> require human approval
                                    └─> NO real PLC write in v1
```

### Advisory Output Fields (required)
- `mode = advisory_only`
- `human_approval_required = true`
- `autonomous_action = false`
- `plc_write_allowed = false`
- `plc_write_performed = false`

---

## Control Architecture
```
[PLC/Drive] <--> [PID Controller] <--> [Phase 2 Advisory (IHCS)]
                      ^
                      | setpoint recommendation (human-approved only)
                      |
              [PPO Setpoint Policy]
                      ^
                      |
              [LSTM Anomaly Score]
                      ^
                      |
              [Runtime Observation Vector]
```

PPO recommends `recommended_delta_setpoint_rpm` or `recommended_setpoint_rpm` only.
PID remains the low-level controller.

---

## DB-RAG Architecture (optional)
```
SQLite historian
 └─> SQL views / summaries
      └─> chunks.jsonl
           └─> embeddings
                └─> local vector index
                     └─> retrieval
                          └─> optional SQL back-reference
                               └─> explanation / audit context (NOT numeric training data)
```
