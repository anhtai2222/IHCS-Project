# artifact_contract.md — IHCS Raspberry Pi Artifact Contract

## Purpose
Defines the required structure and content of the artifact package exported
from Phase 1 to Phase 2.

As of 2026-05-17 the artifact targets the **Linear MPC** runtime. The
deprecated ``ppo_setpoint/`` and ``lstm_dynamics/`` directories have been
removed. See ``shared/contracts/mpc_contract.md`` for the MPC formulation and
``docs/workflow/DECISION_LOG.md`` entry [2026-05-17] for the pivot rationale.

---

## Artifact Directory Structure
```
ihcs_raspi_policy_0.1.0/
├── manifest.json
├── model_card.md
├── checksums.sha256
│
├── preprocessing/
│   ├── scaler.json
│   ├── feature_list.json
│   ├── observation_config.json
│   ├── signal_registry.json
│   └── system_parameters.json
│
├── lstm_anomaly/
│   ├── model.onnx
│   ├── thresholds.json
│   ├── metrics.json
│   └── window_config.json
│
└── mpc/
    ├── plant_model.npz             # A, B, C, D, dt, x_eq, u_eq + metadata
    ├── cost_weights.json           # Q, R, rho_I, rho_T
    ├── constraints.json            # u_min, u_max, du_min, du_max, I_max, T_max
    ├── horizon_config.json         # N, dt (must match plant_model.npz dt)
    └── safety_envelope.json        # runtime clipping/blocking envelope
```

## Release Package
```
Phase_1_PC_Training/artifacts/releases/ihcs_raspi_policy_0.1.0.tar.gz
```

---

## Required manifest.json
```json
{
  "artifact_name": "ihcs_raspi_policy",
  "artifact_version": "0.1.0",
  "target_device": "raspberry_pi",
  "created_at_utc": "[timestamp]",
  "source_historian": "Phase_1_PC_Training/data/historian/ihcs.sqlite",
  "safety_mode": "advisory_only",
  "control_role": "mpc_recommends_pid_setpoint",
  "human_approval_required": true,
  "plc_write_allowed": false,
  "models": {
    "lstm_anomaly": {
      "path": "lstm_anomaly/model.onnx",
      "purpose": "anomaly_detection",
      "thresholds": "lstm_anomaly/thresholds.json"
    },
    "mpc_setpoint": {
      "plant_model": "mpc/plant_model.npz",
      "cost_weights": "mpc/cost_weights.json",
      "constraints": "mpc/constraints.json",
      "horizon_config": "mpc/horizon_config.json",
      "safety_envelope": "mpc/safety_envelope.json",
      "purpose": "command_setpoint_recommendation"
    }
  },
  "preprocessing": {
    "scaler": "preprocessing/scaler.json",
    "feature_list": "preprocessing/feature_list.json",
    "observation_config": "preprocessing/observation_config.json",
    "signal_registry": "preprocessing/signal_registry.json",
    "system_parameters": "preprocessing/system_parameters.json"
  },
  "outputs": {
    "mpc_output": "recommended_delta_setpoint_rpm",
    "recommended_setpoint": "setpoint_rpm",
    "autonomous_action": false,
    "plc_write_performed": false
  }
}
```

---

## What Must NOT Be in the Artifact
- Raw PLC CSV files.
- Full SQLite historian database.
- ``train_windows.npz``, ``val_windows.npz``, ``test_windows.npz``.
- Training scripts or simulation environments.
- Large RAG indexes (unless explicitly packaged as optional context).
- Archived PPO / LSTM dynamics files (these live in ``archive/ppo_legacy/`` and
  must never be bundled).

---

## Phase 2 Verification Requirements
- Phase 2 must verify SHA256 checksums on load (Invariant 10).
- If checksums are invalid or missing: fail closed, produce no advisory output.
- ``manifest.json`` fields ``safety_mode=advisory_only`` and
  ``plc_write_allowed=false`` must be verified.
- The MPC controller (``Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py``)
  must validate that the plant model's recorded ``state_names`` matches
  ``["speed_rpm", "current_a", "temp_c"]`` and ``horizon_config.dt`` matches
  the plant model's ``dt``.
