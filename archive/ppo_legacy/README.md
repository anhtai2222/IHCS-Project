# archive/ppo_legacy/

This directory holds **deprecated** code that was active in the IHCS project prior to
2026-05-17. It is retained for:

1. Thesis comparison (PID baseline vs PID+MPC vs the never-shipped PID+PPO).
2. Reproducing the pre-pivot results if needed during defense.
3. Audit trail per CLAUDE.md ("Always append history. Never erase old entries.").

## Status: DO NOT IMPORT FROM ACTIVE CODE

Nothing under `archive/ppo_legacy/` is on the active import path. The Yocto image
does not bundle it. CI/tests do not run it. Treat this directory as read-only
historical artefacts.

If you find an `import` statement in active code that targets a module under this
directory, **that is a bug**. Fix it by replacing with the MPC equivalent, not by
adding `archive` to `sys.path`.

## What was moved here on 2026-05-17

| Original location | New location | Why |
|---|---|---|
| `Phase_1_PC_Training/rl_env/ihcs_gym_env.py` | `archive/ppo_legacy/Phase_1_PC_Training/rl_env/ihcs_gym_env.py` | Gymnasium env for PPO training — replaced by MPC (no env needed) |
| `Phase_1_PC_Training/rl_env/__init__.py` | `archive/ppo_legacy/Phase_1_PC_Training/rl_env/__init__.py` | Package init |
| `Phase_1_PC_Training/training/train_ppo_setpoint.py` | `archive/ppo_legacy/Phase_1_PC_Training/training/train_ppo_setpoint.py` | PPO training script |
| `Phase_1_PC_Training/training/train_lstm_dynamics.py` | `archive/ppo_legacy/Phase_1_PC_Training/training/train_lstm_dynamics.py` | LSTM dynamics was only consumed by PPO env; no longer needed |
| `Phase_1_PC_Training/configs/ppo_setpoint.yaml` | `archive/ppo_legacy/Phase_1_PC_Training/configs/ppo_setpoint.yaml` | PPO hyperparams / reward weights |
| `Phase_1_PC_Training/configs/lstm_dynamics.yaml` | `archive/ppo_legacy/Phase_1_PC_Training/configs/lstm_dynamics.yaml` | Dynamics LSTM hyperparams |
| `Phase_1_PC_Training/evaluation/compare_pid_vs_ppo_pid.py` | `archive/ppo_legacy/Phase_1_PC_Training/evaluation/compare_pid_vs_ppo_pid.py` | Evaluation harness for PPO |
| `Phase_1_PC_Training/tests/test_ppo_env.py` | `archive/ppo_legacy/Phase_1_PC_Training/tests/test_ppo_env.py` | PPO env unit tests |

## What stayed in the active tree

- `Phase_1_PC_Training/simulation/servo_conveyor_sim.py` — virtual plant. Reused by
  M1 (system identification) for PRBS excitation.
- `Phase_1_PC_Training/simulation/pid_controller.py` — the low-level PID is unchanged.
- `Phase_1_PC_Training/training/train_lstm_anomaly.py` — LSTM **anomaly** model is
  still part of Phase 2. Not archived.
- `Phase_1_PC_Training/configs/lstm_anomaly.yaml` — anomaly hyperparams.

## Why the pivot

See `docs/workflow/DECISION_LOG.md` entry `[2026-05-17] Pivot from PPO to Linear MPC`
for the full rationale. Short version:

- PPO is a black box → hard to defend in the thesis viva.
- PPO has a large sim-to-real gap → requires retraining on real PLC data we don't
  have yet.
- MPC has explicit cost / explicit constraints / textbook stability proofs.
- Linear MPC + osqp solves in <5 ms on a Raspberry Pi 4 → no real-time risk.

See also `archive/ppo_legacy/docs/PPO_RATIONALE_AT_TIME_OF_ARCHIVE.md` for what PPO
was supposed to achieve at the time it was implemented.

## Resurrecting this code (e.g. for thesis comparison plots)

You may copy individual files **back into a scratch workspace** to regenerate
comparison plots, but do not re-introduce them into the deployment path. The
artifact contract (`shared/contracts/artifact_contract.md`) and Yocto recipe
(`Phase_2_RaspberryPi_Deployment/yocto/`) no longer reference any of these files
after 2026-05-17.

To run the archived PPO training locally for comparison only:

```
# from repo root, in a venv that has gymnasium + stable-baselines3 installed
PYTHONPATH=archive/ppo_legacy python -m Phase_1_PC_Training.training.train_ppo_setpoint \
  archive/ppo_legacy/Phase_1_PC_Training/configs/ppo_setpoint.yaml
```

This is **not** supported by the project — outputs are scratch only.
