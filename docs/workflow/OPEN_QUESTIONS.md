# OPEN_QUESTIONS.md — IHCS Open TBDs

_Append-only. Add new TBDs below. Mark resolved items with `[RESOLVED: date]`._

---

## Open TBDs (as of 2026-05-03)

| # | Question | Affects |
|---|----------|---------|
| 1 | Real PLC/drive model? | tag mapping, register addresses |
| 2 | Real register/tag for `setpoint_rpm`? | ingestion, plc_tag_mapping.yaml |
| 3 | Real register/tag for `speed_rpm`? | ingestion, plc_tag_mapping.yaml |
| 4 | Real register/tag for `current_a`? | ingestion, plc_tag_mapping.yaml |
| 5 | Real register/tag for `temp_c`? | ingestion, plc_tag_mapping.yaml |
| 6 | Real register/tag for `voltage_v`? | ingestion, plc_tag_mapping.yaml |
| 7 | Does the drive provide actual torque output? | torque priority, derived_signal_contract |
| 8 | Does the drive provide Iq current? | torque estimation priority |
| 9 | Motor Kt (torque constant, Nm/A)? | system_parameters.yaml, load_torque_est_nm |
| 10 | `no_load_current_a`? | system_parameters.yaml, load_torque_est_nm |
| 11 | `rated_current_a`? | system_parameters.yaml |
| 12 | `rated_torque_nm`? | system_parameters.yaml |
| 13 | Max safe motor current (A)? | safety envelope, ppo_setpoint.yaml |
| 14 | Max safe motor temperature (°C)? | safety envelope, ppo_setpoint.yaml |
| 15 | PLC/log sampling rate (Hz or ms)? | resampling config, window_config |
| 16 | PPO min/max delta setpoint (RPM)? | ppo_setpoint.yaml action space |
| 17 | Absolute setpoint min/max (RPM)? | ppo_setpoint.yaml action space, safety envelope |
| 18 | Is `pid_output_percent` available from PLC? | observation space, signal_registry |
| 19 | Phase 2 interface: CLI, REST API, or dashboard? | Phase 2 HMI design |
| 20 | DB-RAG in v1 or v1.1? | `012-db-rag-index` task priority |

---

## Resolved Questions
_Add resolved items below with `[RESOLVED: date] — answer`_

---

## New Entries

### [2026-05-17] MPC pivot — open TBDs

| # | Question | Affects |
|---|----------|---------|
| 21 | Final value of Q (tracking cost weight)? | `mpc/cost_weights.json` — tune in M2/M4 |
| 22 | Final value of R (control-rate cost weight)? | `mpc/cost_weights.json` |
| 23 | Slack penalties ρ_I, ρ_T? | `mpc/cost_weights.json` |
| 24 | Prediction horizon N (default 20)? | `mpc/horizon_config.json` |
| 25 | Δsetpoint rate limit `du_min`, `du_max` (RPM/tick)? | `mpc/constraints.json` |
| 26 | Number of plant states (3 in v1: speed, current, temp — confirm sufficient)? | `identify_plant.py`, `plant_model.npz` |
| 27 | osqp wall-clock budget on Pi 4 with N=20? | M4 benchmark; if > 10 ms reduce N |
| 28 | Does `meta-openembedded/meta-python` on `walnascar` ship a `python3-osqp` recipe? | M5 Yocto recipe |
| 29 | Sampling period `dt` for MPC (must match plant logger) — default 0.1 s OK? | `horizon_config.json`, plant ID |
| 30 | Incremental MPC formulation (u = Δsetpoint) vs absolute (u = setpoint)? | `mpc_controller.py` design choice in M2 |
