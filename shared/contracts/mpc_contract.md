# mpc_contract.md — IHCS Linear MPC Controller Contract

## Purpose
Defines the mathematical formulation, configuration files, and runtime contract for
the Linear Model Predictive Controller (MPC) used by Phase 2 to recommend PID
setpoint deltas. Replaces the PPO advisor as of 2026-05-17 (see `DECISION_LOG.md`).

---

## Role in the System
- The MPC is the **high-level setpoint advisor**. It does not actuate the conveyor.
- Its output (`recommended_delta_setpoint_rpm`) is a recommendation only — the
  operator must approve before the PID receives a new setpoint.
- The PID remains the low-level controller (Invariant 6 in `safety_invariants.md`).
- The MPC sits inside `Phase_2_RaspberryPi_Deployment/runtime/mpc_controller.py`,
  invoked once per advisory tick by `inference_engine.py`.

---

## State, Input, Output

**State `x ∈ R^n`** (n = 2 as of 2026-08-04):
| Index | Symbol | Unit | Source signal |
|-------|--------|------|---------------|
| 0 | speed | rpm | `speed_rpm` |
| 1 | current (filtered) | A | `current_lp15_a` |

**Input `u ∈ R^m`** (m = 1):
- `u_k = voltage_v` — the applied motor terminal voltage.

> **[2026-08-04] This changed from `x = [speed_rpm, current_a, temp_c]`,
> `u = setpoint_rpm`.** Three measured facts forced it
> (`docs/technical/REAL_DATASET_FEATURE_SPEC.md`):
>
> 1. **No temperature sensor exists.** The I²R estimate standing in for `temp_c`
>    moves 0.54 °C across an entire 7.70 h run — the third mode was fitting
>    numerical noise, not thermal dynamics.
> 2. **Raw `current_a` is not identifiable.** acf(1) = 0.205 at the native rate:
>    it is dominated by measurement noise. The 15 s trailing mean
>    (`current_lp15_a`, acf(1) = 0.986) is the signal that has dynamics.
> 3. **The rig is open loop.** The PLC command register sets motor voltage and
>    speed follows it at 39.27 RPM/V (corr = 0.994). There is no PID tracking a
>    speed setpoint, so the manipulated variable is the voltage command.
>
> `mpc_controller.py` resolves these indices **by name** from the plant model's
> metadata and still supports a thermal state when one is present
> (`has_temp_constraint`), so a future rig with a real temperature sensor needs
> no code change — only a re-identified plant model.

**Output `y = C·x`**: tracking variable for the cost. In v1, `y = speed`.

**Reference `r`**: target speed (operator command, fixed over the prediction horizon).

---

## Discrete-Time Plant Model
The plant is approximated as a linear time-invariant (LTI) discrete state-space model:

```
x_{k+1} = A · x_k + B · u_k
y_k     = C · x_k
```

- Sampling period `dt` = `[TBD — confirm against PLC logger rate]`. Default 0.1 s.
- `A ∈ R^{n×n}`, `B ∈ R^{n×m}`, `C ∈ R^{p×n}`, `D = 0`.
- Identified from data via least-squares in M1. See
  `Phase_1_PC_Training/identification/identify_plant.py` (to be created).
- Re-identification is permitted (and expected) once real PLC data is available.

The model is stored in `mpc/plant_model.npz` (artifact) and `Phase_1_PC_Training/models/plant_model_ss.npz`.

---

## Cost Function

Minimised at every advisory tick over a prediction horizon `N`:

```
J = Σ_{k=0}^{N-1} [ (y_k − r)^T · Q · (y_k − r)  +  Δu_k^T · R · Δu_k ]
  + Σ_{k=0}^{N-1} [ ρ_I · ε_I,k^2  +  ρ_T · ε_T,k^2 ]
```

with `Δu_k = u_k − u_{k-1}`.

| Symbol | Shape | Meaning |
|--------|-------|---------|
| Q | p × p (≻ 0) | Tracking-error weight on `y` |
| R | m × m (≻ 0) | Control-rate weight (smoothness) |
| ρ_I | scalar (≫ 0) | Slack penalty for current constraint |
| ρ_T | scalar (≫ 0) | Slack penalty for temperature constraint |
| N | scalar (int) | Prediction horizon (steps). Suggested default `N = 20`. |

The cost is quadratic in `(x, u, ε)` → MPC is a strictly convex QP per tick.

**Why quadratic (and not L1 as in the deprecated PPO reward):**
quadratic cost grows faster near reference → drives `y → r` more aggressively at small
errors while remaining well-behaved for QP solvers (analytic gradients, single-shot
solution via osqp).

---

## Constraints

**Hard constraints** (always enforced by the QP):
```
u_min ≤ u_k ≤ u_max           # Δsetpoint or absolute setpoint bounds
Δu_min ≤ Δu_k ≤ Δu_max         # rate-of-change limit
```

**Soft constraints** (enforced via slack variables `ε ≥ 0`, penalised heavily in cost):
```
I_k ≤ I_max + ε_I,k            # motor current upper bound
T_k ≤ T_max + ε_T,k            # motor temperature upper bound
ε_I,k ≥ 0,  ε_T,k ≥ 0
```

Slacks are used (rather than hard constraints) because temperature and current are
**predicted** from the linear plant model — model error can push the QP into
infeasibility otherwise. The `ρ_I`, `ρ_T` penalties (≫ 0) ensure violations are
strongly discouraged but never make the problem infeasible.

`u_min`, `u_max`, `Δu_min`, `Δu_max`, `I_max`, `T_max` are all `[TBD]` and live in
`mpc/constraints.json`. See `OPEN_QUESTIONS.md` items 13, 14, 17.

---

## Solver

- **Library**: [osqp](https://osqp.org/) (Operator Splitting QP solver, written in C,
  Python binding via `pip install osqp`, cross-compiles for ARM64 on Yocto).
- **Settings**:
  - `eps_abs = 1e-4`
  - `eps_rel = 1e-4`
  - `max_iter = 4000`
  - `verbose = False`
  - `warm_start = True` (reuse solution from previous tick)
- **Wall-clock budget**: < 10 ms per tick on Raspberry Pi 4 (target). Measure and
  record in M4. If exceeded, reduce `N` before relaxing solver tolerances.

**Solver status mapping** (osqp → advisory behaviour):
| osqp status | Advisory behaviour |
|-------------|-------------------|
| `solved` | Emit recommendation. |
| `solved_inaccurate` | Emit recommendation but flag `confidence` reduction. |
| `primal_infeasible` | Block (Invariant 15). `block_reason = "mpc_infeasible"`. |
| `dual_infeasible` | Block. `block_reason = "mpc_dual_infeasible"`. |
| `max_iter_reached` | Block. `block_reason = "mpc_max_iter"`. |
| any other | Block. `block_reason = "mpc_solver_error"`. |

---

## Configuration Files in the Artifact

```
mpc/
├── plant_model.npz           # arrays: A, B, C, D, dt
├── cost_weights.json         # Q (list of lists), R (list of lists), rho_I, rho_T
├── constraints.json          # u_min, u_max, du_min, du_max, I_max, T_max
└── horizon_config.json       # N (int), dt (float, must match plant_model.npz)
```

Each file is checksummed in `checksums.sha256` and verified at load time by
`artifact_loader.py`. Missing or corrupted → fail closed (Invariant 10).

**`cost_weights.json` example**:
```json
{
  "Q":   [[1.0]],
  "R":   [[0.1]],
  "rho_I": 1000.0,
  "rho_T": 1000.0
}
```

**`constraints.json` example** (values are `[TBD]` until first calibration):
```json
{
  "u_min": "[TBD]",
  "u_max": "[TBD]",
  "du_min": "[TBD]",
  "du_max": "[TBD]",
  "I_max": "[TBD]",
  "T_max": "[TBD]"
}
```

**`horizon_config.json`**:
```json
{
  "N": 20,
  "dt": 0.1
}
```

---

## Runtime Contract (per advisory tick)

1. `inference_engine.py` builds the current state vector `x_0` from the observation
   dict (reads `speed_rpm`, `current_lp15_a`).
2. Reads the reference `r` from `observation["setpoint_rpm"]` (the operator's commanded
   setpoint, unchanged unless the operator approved a previous advisory).
3. Calls `mpc_controller.compute(x_0, r, u_prev)` →
   `{delta_u, u_next, status, slack_violation}`.
4. If `status != "solved"` → block per Invariant 15, exit.
5. Apply safety envelope (defense-in-depth) to clip/block further if needed.
6. Emit advisory JSON with the new `model_evidence` keys (see below).

**Caching**: `mpc_controller` may cache the QP problem structure (sparsity pattern of
P, A_qp matrices) between ticks and only update the right-hand-side / linear cost
vector. This is mandatory for hitting the <10 ms budget — building osqp from scratch
each tick takes ~5–20 ms by itself.

---

## Advisory JSON Field Changes (delta from `advisory_contract.md`)

**Renamed / removed** in `model_evidence`:
- `ppo_policy_version` → **`mpc_controller_version`** (string, semver).

**Added** in `model_evidence`:
- `mpc_solver_status` (string): one of `solved`, `solved_inaccurate`,
  `primal_infeasible`, `dual_infeasible`, `max_iter_reached`, `solver_error`.
- `mpc_iterations` (int): osqp iteration count.
- `mpc_solve_ms` (float): wall-clock solve time in milliseconds.
- `mpc_slack_violation_current_a` (float, 0 if no violation): magnitude of
  ε_I at the first prediction step.
- `mpc_slack_violation_temp_c` (float, 0 if no violation, **`null` when the plant
  has no thermal state — the case since 2026-08-04**): magnitude of ε_T at the
  first prediction step.

**Unchanged**: `lstm_anomaly_score`, `anomaly_threshold`, and all `safety.*` fields.

The advisory_contract.md will be updated in M3 to reflect these renames; until then,
this contract is the authoritative spec.

---

## Tuning Notes (for thesis write-up)
- **Increasing Q** → tighter tracking, higher control effort, more aggressive
  setpoint changes.
- **Increasing R** → smoother setpoint trajectory, slower convergence.
- **Increasing N** → better anticipation of constraints, more compute. For a 0.1 s
  control rate on a servo with τ ≈ 0.3 s, `N = 20` covers ~6× the dominant time
  constant — sufficient.
- **ρ_I / ρ_T** should be ≥ 1000 × max(Q diag) so a constraint violation costs more
  than any tracking improvement could buy. Document the chosen ratio in the thesis.

---

## What is Explicitly Out of Scope (v1)
- LTV-MPC, NMPC, robust MPC, tube MPC, learning-based MPC.
- Online plant re-identification.
- Time-varying or state-dependent constraints.
- Multi-rate MPC (different `dt` for state vs input).
- Direct integration of LSTM dynamics into the MPC prediction model.

These may appear in v2 but are not part of the v1 thesis scope.
