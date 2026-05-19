# DATA_FLOW.md — IHCS Data Flow

---

## Phase 1 Data Flow

### 1. Input
```
Phase_1_PC_Training/data/raw/sample_plc.csv
  Columns: timestamp, tag, value [, quality, source_method]
  Quality: 1=measured_good, 2=derived_or_estimated, 3=filled, 0=invalid
```

### 2. Ingestion → SQLite
```
CSV rows
 └─> validate schema
      └─> apply plc_tag_mapping.yaml (PLC tag → canonical name)
           └─> INSERT into timeseries_samples (signal_id, run_id, timestamp, value, quality, source_method)
                └─> invalid rows → ingestion_errors table
```

### 3. Derived Signal Computation
```
timeseries_samples (measured signals)
 └─> tracking_error_rpm = setpoint_rpm - speed_rpm  (quality=2)
 └─> load_torque_est_nm = Kt * max(current_a - no_load_current_a, 0)  (quality=2)
 └─> setpoint_delta_rpm = setpoint_rpm[t] - setpoint_rpm[t-1]  (quality=2)
 └─> speed_delta_rpm = speed_rpm[t] - speed_rpm[t-1]  (quality=2)
 └─> INSERT back into timeseries_samples with quality=2
```

### 4. Export Wide Time-Series
```
SQLite timeseries_samples (pivot by canonical signal names)
 └─> Phase_1_PC_Training/data/processed/timeseries_wide.csv
      Columns: timestamp, setpoint_rpm, speed_rpm, current_a, temp_c, voltage_v,
               load_torque_est_nm, tracking_error_rpm, setpoint_delta_rpm,
               speed_delta_rpm, pid_output_percent, operation_mode, alarm_code
```

### 5. Preprocessing
```
timeseries_wide.csv
 └─> resample to uniform interval (deterministic)
      └─> fill gaps (forward-fill, max gap configurable)
           └─> quality filter (drop samples with quality=0)
                └─> split: train (70%) / validation (15%) / test (15%)
                     └─> fit scaler on TRAIN ONLY
                          └─> transform all splits
                               └─> create sliding windows (window_size, stride configurable)
```

### 6. Processed Outputs
```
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

### 7. Model Training
```
train_windows.npz → LSTM dynamics training → lstm_dynamics/model.onnx
train_windows.npz → LSTM anomaly training  → lstm_anomaly/model.onnx
simulation env    → PPO training            → ppo_setpoint/policy.onnx
```

### 8. Artifact Export
```
models + preprocessing metadata + configs
 └─> Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0/
      └─> manifest.json, checksums.sha256, model_card.md
      └─> Phase_1_PC_Training/artifacts/releases/ihcs_raspi_policy_0.1.0.tar.gz
```

---

## Phase 2 Data Flow

### 1. Load Artifact
```
ihcs_raspi_policy_0.1.0.tar.gz
 └─> verify SHA256 checksums (fail closed if invalid)
      └─> load manifest.json
           └─> verify safety_mode=advisory_only, plc_write_allowed=false
                └─> load ONNX models + scaler + configs
```

### 2. Runtime Inference
```
Live observation (current PLC state or simulated state)
 └─> normalize using scaler.json
      └─> LSTM anomaly inference → anomaly_score, risk_level
           └─> PPO setpoint inference → recommended_delta_setpoint_rpm
                └─> apply safety envelope (clip / block)
                     └─> optional RAG retrieval → explanation context
                          └─> produce advisory JSON
```

### 3. Advisory Output
```
advisory.json:
  mode: advisory_only
  human_approval_required: true
  autonomous_action: false
  plc_write_allowed: false
  plc_write_performed: false
  recommendation: { recommended_delta_setpoint_rpm, recommended_setpoint_rpm, confidence }
  safety: { safety_envelope: pass|block, ... }
```

---

## What is NOT in the Data Flow
- No PLC register writes.
- No RAG chunks used as LSTM/PPO training data.
- No raw CSV rows embedded directly into RAG.
- No scaler fitted on validation or test data.
