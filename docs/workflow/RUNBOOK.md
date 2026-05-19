# RUNBOOK.md — IHCS Operational Runbook

_Append-only when adding new procedures. Update existing procedures in-place with date stamp._

---

## Phase 1 — Create Historian and Ingest CSV
```bash
python -m Phase_1_PC_Training.db.create_historian \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite

python -m Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv \
  --input Phase_1_PC_Training/data/raw/sample_plc.csv \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
  --run-id smoke_plc_001
```

## Phase 1 — Derive Signals
```bash
python -m Phase_1_PC_Training.preprocessing.derive_signals \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
  --config Phase_1_PC_Training/configs/project.yaml
```

## Phase 1 — Export Timeseries and Build Dataset
```bash
python -m Phase_1_PC_Training.preprocessing.export_timeseries_csv \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
  --run-id smoke_plc_001 \
  --output Phase_1_PC_Training/data/processed/timeseries_wide.csv

python -m Phase_1_PC_Training.datasets.build_lstm_dataset \
  --config Phase_1_PC_Training/configs/dataset.yaml
```

## Phase 1 — Train Models
```bash
python -m Phase_1_PC_Training.training.train_lstm_dynamics \
  --config Phase_1_PC_Training/configs/lstm_dynamics.yaml

python -m Phase_1_PC_Training.training.train_lstm_anomaly \
  --config Phase_1_PC_Training/configs/lstm_anomaly.yaml

python -m Phase_1_PC_Training.training.train_ppo_setpoint \
  --config Phase_1_PC_Training/configs/ppo_setpoint.yaml
```

## Phase 1 — Evaluate and Export
```bash
python -m Phase_1_PC_Training.evaluation.compare_pid_vs_ppo_pid \
  --config Phase_1_PC_Training/configs/ppo_setpoint.yaml

python -m Phase_1_PC_Training.export.package_for_raspi \
  --config Phase_1_PC_Training/configs/export_raspi.yaml
```

## Phase 1 — Run Tests
```bash
python -m pytest Phase_1_PC_Training/tests
```

## Phase 2 — Verify Artifact and Run Advisory
```bash
python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact \
  Phase_2_RaspberryPi_Deployment/models/ihcs_raspi_policy_0.1.0

python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke \
  Phase_2_RaspberryPi_Deployment/models/ihcs_raspi_policy_0.1.0

python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes

python -m pytest Phase_2_RaspberryPi_Deployment/tests
```

## Docker — Build and Test
```bash
docker compose -f docker/compose.yaml build phase1
docker compose -f docker/compose.yaml run --rm phase1 python -m pytest Phase_1_PC_Training/tests
```

## Safety Grep
```bash
grep -R "write_register\|write_registers\|write_coil\|write_coils\|write_multiple_registers\|write_multiple_coils" \
  shared Phase_2_RaspberryPi_Deployment || true
```
Expected v1 result: no matches.

---

## Notes
_Add operational notes below_
