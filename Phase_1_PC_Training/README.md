# Phase_1_PC_Training/ — IHCS Phase 1 Training Pipeline

Runs on laptop/PC. Ingests PLC/simulation data, trains models, and exports a Raspberry Pi artifact.

## Directory Structure
```
Phase_1_PC_Training/
├── configs/          # YAML configs (system_parameters, plc_tag_mapping, signal_registry, model configs)
├── data/
│   ├── raw/          # Raw PLC CSV files (gitignored)
│   ├── historian/    # SQLite historian (gitignored)
│   ├── processed/    # Exported datasets (gitignored)
│   └── external/     # External reference data (gitignored)
├── db/               # SQLite historian creation and queries
├── preprocessing/    # CSV ingestion, derived signals, timeseries export
├── datasets/         # Dataset building (windows, splits, scaler)
├── simulation/       # Servo conveyor simulation and PID controller
├── rl_env/           # PPO Gym environment
├── models/           # Trained model outputs (gitignored)
├── training/         # LSTM and PPO training scripts
├── pipelines/        # End-to-end pipeline orchestration
├── db_rag/           # DB-RAG chunk generation and indexing (optional)
├── evaluation/       # PID vs PPO+PID evaluation
├── export/           # Artifact packaging for Raspberry Pi
├── artifacts/        # Exported artifacts (gitignored)
├── reports/          # Evaluation reports (gitignored)
├── scripts/          # Utility scripts
└── tests/            # Unit and smoke tests
```

## Status
Skeleton only. See `.tasks/` for implementation order.

## Key Commands
See `docs/workflow/RUNBOOK.md` for full command reference.
