# PPO Rationale at Time of Archive (2026-05-17)

Frozen snapshot of what the PPO setpoint advisor was intended to do, written at the
moment of archiving so future readers can compare against the Linear MPC replacement.

## What PPO was supposed to do
- Sit above the PID loop as a high-level advisor.
- Each tick (~100 ms), recommend a Δsetpoint in RPM to the operator.
- Maximise tracking accuracy while keeping motor current and temperature in
  safe ranges.
- Output `recommended_delta_setpoint_rpm` only — never PWM, never PLC writes
  (per Invariant 5, which has since been reframed to be controller-agnostic).

## What the PPO reward function looked like

From `archive/ppo_legacy/Phase_1_PC_Training/rl_env/ihcs_gym_env.py` (`_compute_reward`):

```
if  current > I_max  OR  temp > T_max:
    r = -100.0                              # soft barrier
else:
    r = w_track    · |tracking_error| / 100
      + w_curr     · max(0, I - 2.0)
      + w_temp     · max(0, T - 50.0)
      + w_sp_change · |Δsetpoint| / 100
```

Default weights:
- `w_track = -1.0`
- `w_curr = -0.3`
- `w_temp = -0.5`
- `w_sp_change = -0.2`

All terms are L1 (absolute value) — chosen over L2 at the time without recorded
justification. The MPC replacement uses quadratic cost (L2) explicitly because
that gives stronger gradients near the reference and is the standard QP form.

## What PPO required (and why that became a problem)
- **AWS GPU instance** for training (p3/g4dn/g5) — see
  `requirements-aws-gpu.txt`.
- **`stable_baselines3` + `gymnasium`** — large Python dependencies, and SB3 in
  particular is hard to recipe for Yocto on ARM64.
- **Real PLC data for sim-to-real retraining** — we never had this. PPO was
  always trained against `ServoConveyorSim` with `[TBD]` parameters.
- **12+ hyperparameters** (γ, λ, ε_clip, lr, entropy_coef, gae_lambda, n_steps,
  batch_size, n_epochs, plus 4 reward weights) → very expensive to tune and
  impossible to defend in a thesis viva without empirical sweeps.

## Why we replaced it with Linear MPC
- 3 hyperparameters with physical meaning (Q, R, N).
- Hard constraints are part of the QP, not a soft penalty.
- No training needed — system identification produces the plant model in seconds.
- osqp solves the QP in <5 ms on Pi 4. No real-time gap.
- Recursive feasibility is a textbook proof. Lyapunov arguments fit on one
  thesis page.
- LSTM **anomaly** detection is kept (it doesn't depend on PPO). Only LSTM
  **dynamics** was archived because PPO was its only consumer.

## What PPO did achieve (so we don't oversell the deprecation)
- Trained to convergence on simulated data; reward curves available in
  `archive/ppo_legacy/Phase_1_PC_Training/configs/ppo_setpoint.yaml`'s tensorboard
  output (no longer captured — regenerate from scratch if needed).
- ONNX export pipeline was working — see archived `train_ppo_setpoint.py`. The
  ONNX inference path in `Phase_2_RaspberryPi_Deployment/runtime/inference_engine.py`
  (still active at the moment of writing) was driven by this export.
- PPO was never deployed to real hardware. No incident, no failure — just
  superseded before first hardware run.

## Mapping PPO concepts to MPC equivalents (for thesis comparison)

| PPO term | MPC equivalent | Notes |
|---|---|---|
| `tracking_error_weight` | `Q[speed, speed]` | MPC uses quadratic, PPO used linear |
| `setpoint_change_penalty_weight` | `R[setpoint, setpoint]` | Control-rate penalty |
| `current_penalty_weight` | `rho_I` (slack penalty) | Soft → soft, similar role |
| `temperature_penalty_weight` | `rho_T` (slack penalty) | Soft → soft |
| `unsafe_state_penalty = -100` | Hard QP constraint | MPC removes this case from feasible set |
| `min_delta` / `max_delta` | `u_min` / `u_max` | Direct mapping |
| Discount γ | Prediction horizon N | Finite-horizon vs discounted infinite |
| Policy network πθ | QP solver (osqp) | Explicit vs learned |

This table is a useful slide in the thesis: "what changed when we replaced PPO
with MPC, and why each change is an improvement for this problem."
