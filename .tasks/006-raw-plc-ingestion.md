# 006-raw-plc-ingestion.md — Raw PLC CSV Ingestion

## Goal
Implement CSV validation and ingestion into SQLite historian.

## Status
PENDING

## Prerequisites
- Task 005 completed (SQLite schema exists).

## Instructions
1. Read `shared/contracts/raw_plc_csv_contract.md`.
2. Implement `Phase_1_PC_Training/preprocessing/ingest_raw_plc_csv.py`:
   - Validate CSV schema (timestamp, tag, value required; quality, source_method optional).
   - Apply `plc_tag_mapping.yaml` to map PLC tags to canonical names.
   - Insert valid rows into `timeseries_samples`.
   - Log invalid rows (bad timestamps, unknown tags, quality=0) to `ingestion_errors`.
   - Create a run record in `runs` table.
3. Create a sample CSV at `Phase_1_PC_Training/data/raw/sample_plc.csv`.
4. Write tests in `Phase_1_PC_Training/tests/test_ingestion.py`.

## Output Files
```
Phase_1_PC_Training/preprocessing/ingest_raw_plc_csv.py
Phase_1_PC_Training/preprocessing/__init__.py
Phase_1_PC_Training/data/raw/sample_plc.csv
Phase_1_PC_Training/tests/test_ingestion.py
```

## Command to Test
```bash
python -m Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv \
  --input Phase_1_PC_Training/data/raw/sample_plc.csv \
  --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
  --run-id smoke_plc_001
```

## Acceptance Criteria
- [ ] CSV with `timestamp,tag,value` ingests successfully.
- [ ] CSV with `timestamp,tag,value,quality,source_method` ingests successfully.
- [ ] Invalid rows logged to `ingestion_errors` table.
- [ ] Unknown tags logged to `ingestion_errors`, not dropped silently.
- [ ] PLC tag mapping applied.
- [ ] Tests pass.

## Notes
- `sample_plc.csv` should cover all canonical signals.
- Do not commit the generated SQLite DB.
