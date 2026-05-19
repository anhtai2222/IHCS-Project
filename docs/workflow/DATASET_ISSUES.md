# DATASET_ISSUES.md — IHCS Dataset Quality and Acquisition Issues

_Append-only. Record data quality problems, missing signals, acquisition failures, and anomalies._

---

## Entry Template
```
### [YYYY-MM-DD] Issue Title
- **Signal(s)**: Which signals are affected.
- **Issue**: Description of the problem.
- **Impact**: What downstream steps are affected.
- **Resolution**: How it was/will be resolved (or OPEN).
- **Quality flag**: 0=invalid | 1=good | 2=derived | 3=filled
```

---

## Known Issues (pre-implementation)

### [2026-05-03] No real PLC data available yet
- **Signal(s)**: All canonical signals.
- **Issue**: No real PLC or drive hardware connected. No historical CSV available.
- **Impact**: Training must use simulation data until real data is acquired.
- **Resolution**: OPEN — obtain real PLC data or confirm simulation parameters match real system.
- **Quality flag**: N/A

---

## New Entries
_Add below_
