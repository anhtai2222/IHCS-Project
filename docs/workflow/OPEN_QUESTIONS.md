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

- **#5 — Real register/tag for `temp_c`?** [RESOLVED: 2026-06-06] — There is **no
  temperature sensor** on this hardware. `temp_c` is supplied as a derived I²R
  thermal estimate (quality flag 2 + `source_method: thermal_estimate_i2r`),
  kept as an MPC plant state / LSTM anomaly feature. `measured_or_derived` stays
  `measured` (historian sense: ingested external input; "derived" is reserved for
  `derive_signals` outputs). See DATASET_ISSUES.md [2026-06-06] and
  DECISION_LOG.md [2026-06-06].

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

### [2026-06-06] Temperature handling — open TBDs

| # | Question | Affects |
|---|----------|---------|
| 31 | `max_safe_temp_c` (=85.0) is defined in `system_parameters.yaml` but **no runtime code reads it** — temperature is only a *soft* MPC slack (`T_max`), never a hard safety block. Should the safety envelope enforce a hard temp block? | `safety_envelope.py`, SAFETY_AUDIT_LOG — deliberate safety change, deferred |
| 32 | `temp_c` is an I²R estimate, not measured. What calibration validates the estimator against real motor thermals before relying on it for anomaly/MPC? | `system_parameters.yaml` (Kt, thermal params), DATASET_ISSUES [2026-06-06] |

### [2026-07-28] Bench-rig data pipeline — open TBDs

| # | Question | Affects |
|---|----------|---------|
| 33 | `D8116` full-scale calibration. The register is a 12-bit command word (0..4095); `raw_source_mapping.yaml` uses `scale = 660/4095 = 0.161172`, i.e. full-scale command == max observed feedback speed (D120 max 659 RPM). Confirm against the drive's actual scaling parameter. | `raw_source_mapping.yaml`, every setpoint-derived signal, MPC `u_max` |
| 34 | Mechanical time constant `simulation.motor_time_constant_s = 2.0 s`. Chosen so the discrete pole at dt=1 s is exp(-0.5)=0.61 (well conditioned for least squares), not measured. Needs a real step-response test. | `system_parameters.yaml`, plant model `A`, MPC horizon |
| 35 | MPC QP unit scaling. Tracking cost is RPM^2 while the slack costs are A^2 and degC^2, ~8 orders apart. Making `rho_I` physically competitive (~5e7) makes osqp hit `max_iter` at 20-22 ms/solve. Proper fix is per-state scaling inside `mpc_controller.py` (e.g. current in mA), which changes `state_names`, the MPC name guard and `inference_engine.py`'s x0 — a safety-tier change. | `mpc_controller.py`, `identify_plant.py`, `inference_engine.py`, `mpc_contract.md` |
| 36 | Are `D4` / `D5` / `D6` genuinely unused, or were they simply not polled during acquisition? All three are constant 0 across 50 000 rows. `D4`->`operation_mode` and `D5`->`alarm_code` are mapped but excluded from features. | `raw_source_mapping.yaml`, feature set |
| 37 | The `INA_mA` range is exactly [20.0, 250.0] mA and `INA_V` exactly [0.0, 14.0] V — suspiciously round bounds. Are these the INA219 shunt's measurement ceiling (i.e. the signal clips), or the true operating envelope? Determines whether the synthesis ranges are physical limits or artefacts. | `raw_source_mapping.yaml` observed ranges, anomaly realism |
| 38 | Anomaly episode severities (`_fault_profile` multipliers in `synthesize_dataset.py`) are engineering estimates, not observed faults. Detection rates measured against them are therefore an upper bound on real-world performance. | `evaluation/evaluate_anomaly_detector.py` results, thesis claims |

---

## [2026-08-04] New / closed

**Closed**
- **#31** (should the safety envelope hard-block on `max_safe_temp_c`?) —
  **closed as not-applicable.** There is no temperature sensor and `temp_c` was
  removed from the signal set; `max_safe_temp_c` deleted from
  `system_parameters.yaml`.
- **#32** (calibrate the I²R temp estimator against real thermals) —
  **closed as not-applicable**, same reason.
- **#35** (MPC soft current/temperature constraints effectively inert) —
  **partially closed**: the temperature slack is gone entirely; the current
  slack now acts on `current_lp15_a` against a limit (0.15 A) that is
  reachable, unlike the previous 0.30 A which sat ~10× above anything the rig
  draws. Whether `rho_I` is now well-scaled must be re-checked after the next
  training run.

**Open**
- **#33** (confirm the command-register scaling against the drive parameter) —
  **still open and more important**: the register is now known to command
  voltage with a saturating characteristic, calibrated from 13 measured
  anchors. Confirm against the drive's configuration at commissioning.
- **#36** (new) — the advisory wire fields are still named
  `recommended_delta_setpoint_rpm` / `recommended_setpoint_rpm` although the
  quantity is a drive command on an open-loop rig. `type` was renamed to
  `command_setpoint_recommendation`; a full field rename is a coordinated
  Phase 2 + artifact + test change with no functional benefit. Decide whether
  to do it before the first field deployment.
- **#37** (new) — excitation. The current file yields ~10 genuine operating
  point steps, most inside one 7-minute burst, which is marginal for state-space
  identification and forced a blocked train/val split. Agree a deliberate
  excitation procedure (multi-level steps or PRBS) for the next acquisition.
- **#38** (new) — is the open-loop configuration intended for the final system?
  The architecture documents a PID whose setpoint the MPC advises, but no such
  loop appears in the data. If a speed loop will exist, re-acquire after it is
  commissioned; if not, the PID language should be removed project-wide.
- **#39** (new, 2026-08-08) — why did the command register's scaling change
  between `ai_training_data4.csv` and `ai_training_data6/7.csv`? Register ~3200
  gave 20.63 V / 809 RPM then and 23.94 V / 964 RPM now, and data4's saturation
  knee at 3314 is never reached on the new files. Until this is explained, no
  calibration may be carried across acquisitions. Confirm against the drive's
  scaling parameter at commissioning (relates to #33).
- **#40** (new, 2026-08-08) — **the highest-priority data gap.** Both new files
  are strictly monotonic UP sweeps: 832 register transitions, zero decreases.
  The plant is never observed decelerating, so the identified `A, B` describe
  deceleration only by assuming linearity. Agree a bidirectional excitation
  procedure (up-and-down staircase, or PRBS) before the next acquisition.
  Supersedes the excitation half of #37, which the sweep coverage resolved.
- **#41** (new, 2026-08-08) — what anomalous base rate should detection be
  reported at? Episodes are currently scaled to 15% of test rows (realised
  17.6%) so precision stays interpretable. Real fault rates are far lower, which
  would depress precision further. Agree a reporting convention before the
  numbers go into the thesis.
