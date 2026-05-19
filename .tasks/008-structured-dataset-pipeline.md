# 008-structured-dataset-pipeline.md — Structured Dataset Pipeline

## Goal
Export SQLite historian into ML-ready processed datasets.

## Status
PENDING

## Prerequisites
- Task 007 completed (derived signals available in SQLite).

## Instructions
1. Implement `Phase_1_PC_Training/preprocessing/export_timeseries_csv.py`:
   - Export wide time-series from SQLite (pivot timeseries_samples by canonical signal).
   - Apply quality filtering (configurable minimum quality threshold).
   - Output `timeseries_wide.csv`.
2. Implement `Phase_1_PC_Training/datasets/build_lstm_dataset.py`:
   - Read `timeseries_wide.csv`.
   - Resample to uniform interval (configurable).
   - Fill gaps (forward-fill, max gap configurable).
   - Split train (70%) / validation (15%) / test (15%) by time — no shuffling.
   - **Fit scaler on train split ONLY**.
   - Transform all splits.
   - Create sliding windows (window_size, stride configurable).
   - Save `train_windows.npz`, `val_windows.npz`, `test_windows.npz`.
   - Save `scaler.json`, `window_config.json`, `split_config.json`.
   - Save snapshot files: `feature_list.json`, `signal_registry_snapshot.json`, etc.
   - Generate `data_quality_report.json`.
3. Write tests.

## Output Files
```
Phase_1_PC_Training/preprocessing/export_timeseries_csv.py
Phase_1_PC_Training/datasets/build_lstm_dataset.py
Phase_1_PC_Training/datasets/__init__.py
Phase_1_PC_Training/tests/test_dataset_pipeline.py
Phase_1_PC_Training/data/processed/  (all outputs — gitignored)
```

## Acceptance Criteria
- [ ] `timeseries_wide.csv` generated.
- [ ] Train/val/test windows generated without time-leakage.
- [ ] Scaler fitted on train split only (verified by test).
- [ ] All metadata snapshot files generated.
- [ ] `data_quality_report.json` generated.
- [ ] Tests pass.
