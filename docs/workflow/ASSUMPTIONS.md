# ASSUMPTIONS.md — IHCS Working Assumptions

_Append-only. Record assumptions made during design and implementation. Flag when invalidated._

---

## Entry Template
```
### [YYYY-MM-DD] Assumption Title
- **Assumption**: What is assumed.
- **Basis**: Why this assumption was made.
- **Risk if wrong**: What breaks if false.
- **Status**: Active | Invalidated (date)
```

---

## Active Assumptions

### [2026-05-03] CSV input has at minimum timestamp, tag, value columns
- **Assumption**: Raw PLC logs provide at minimum `timestamp,tag,value`. Quality and source_method are optional.
- **Basis**: Contract design in `shared/contracts/raw_plc_csv_contract.md`.
- **Risk if wrong**: Ingestion pipeline needs a different parser path.
- **Status**: Active

### [2026-05-03] Raspberry Pi can run ONNX inference
- **Assumption**: Phase 2 target device supports ONNX Runtime (ARM build).
- **Basis**: ONNX Runtime has ARM/Raspberry Pi support.
- **Risk if wrong**: Need to use TFLite or quantized PyTorch Mobile instead.
- **Status**: Active

### [2026-05-03] Motor torque constant Kt is configurable
- **Assumption**: Kt and no_load_current_a will be provided by the user as system parameters.
- **Basis**: Torque estimation formula `Kt * max(I - I_no_load, 0)` requires these.
- **Risk if wrong**: Torque estimation falls back to simpler current proxy.
- **Status**: Active

### [2026-05-03] PID output percent signal is available or can be simulated
- **Assumption**: `pid_output_percent` is available as a PLC tag or can be computed from drive output.
- **Basis**: Included as PPO observation feature.
- **Risk if wrong**: Observation space must be redesigned without this feature.
- **Status**: Active

---

## New Entries
_Add below_
