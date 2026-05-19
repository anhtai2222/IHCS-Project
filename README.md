# IHCS — Intelligent Hierarchical Control System for Servo Conveyor

## Overview
IHCS is a laptop-first ML training pipeline (Phase 1) and a Raspberry Pi advisory runtime (Phase 2) for a servo conveyor system.

Phase 1 ingests PLC/simulation data, trains LSTM and PPO models, and exports a Raspberry Pi-ready artifact.
Phase 2 loads the artifact and produces advisory-only PID setpoint recommendations. Human approval is required before any action.

## Safety Constraints
- Phase 2 v1 is advisory-only. No autonomous actuation.
- No real PLC writes in v1.
- PPO recommends PID setpoint or delta setpoint only.
- Human approval is mandatory.
- See `shared/safety/` for the full safety contract.

## Repository Structure
```
IHCS/
├── CLAUDE.md                        # Agent instructions (read first)
├── README.md
├── PRD.md                           # Product requirements
├── TODO.md                          # Active task list
├── .gitignore
├── .dockerignore
├── docs/
│   ├── technical/                   # Architecture, data flow, safety docs
│   ├── content/                     # Content strategy
│   └── workflow/                    # Persistent agent memory files
├── shared/
│   ├── contracts/                   # Interface contracts between phases
│   └── safety/                      # Safety invariants
├── Phase_1_PC_Training/             # Training pipeline
├── knowledge/                       # DB-RAG / knowledge layer (optional)
├── Phase_2_RaspberryPi_Deployment/  # Advisory runtime
├── docker/                          # Dev/smoke-test Docker environment
└── .tasks/                          # Numbered task files for agents
```

## Quick Start (Phase 1)
```bash
# Create SQLite historian
python -m Phase_1_PC_Training.db.create_historian \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite

# Ingest raw PLC CSV
python -m Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv \
  --input Phase_1_PC_Training/data/raw/sample_plc.csv \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
  --run-id smoke_plc_001

# Run tests
python -m pytest Phase_1_PC_Training/tests
```

## Quick Start (Docker)
```bash
docker compose -f docker/compose.yaml build phase1
docker compose -f docker/compose.yaml run --rm phase1 python -m pytest Phase_1_PC_Training/tests
```

## Implementation Status
See `TODO.md` and `docs/workflow/PROJECT_STATE.md`.

## Safety Verification
```bash
grep -R "write_register\|write_coil" shared Phase_2_RaspberryPi_Deployment || true
```
Expected for v1: no reachable real PLC write path.
# IHCS-Project
