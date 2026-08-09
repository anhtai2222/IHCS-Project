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

### [2026-06-06] `temp_c` has no hardware sensor — supplied as an I²R estimate
- **Signal(s)**: `temp_c`.
- **Issue**: The target motor/drive has **no physical temperature sensor**. The
  4 truly measured signals available from the system database are
  `setpoint_rpm`, `speed_rpm`, `current_a` (I), `voltage_v` (U). `temp_c` cannot
  be measured.
- **Impact**: `temp_c` is still needed as an MPC plant state and an LSTM anomaly
  feature, so it is **estimated** from current via the simulator's I²R thermal
  model (same approach as `load_torque_est_nm`). It must therefore be treated as
  derived/estimated, not measured.
- **Resolution**: registry updated — `temp_c` keeps `measured_or_derived:
  measured` (in the historian sense it is INGESTED as an external input, not
  produced by the `derive_signals` step — which is the project's meaning of
  "derived", carrying a hard quality=2 invariant on its inserted samples). Its
  estimated origin is instead recorded via `quality_flag_default: 2`
  (derived_or_estimated) and `source_method: thermal_estimate_i2r`. Resolution
  remains **OPEN** pending either a real thermal sensor or a validated
  calibration of the I²R estimator against real hardware. See DECISION_LOG.md
  [2026-06-06] and OPEN_QUESTIONS.md #5.
- **Quality flag**: 2 (derived_or_estimated).
- **Note**: an earlier attempt to set `measured_or_derived: derived` broke
  `test_derived_signals.py::test_derived_quality_is_2` — confirming that in this
  pipeline "derived" strictly means "computed by `derive_signals`" (only
  `tracking_error_rpm`, `load_torque_est_nm`, `setpoint_delta_rpm`,
  `speed_delta_rpm`). Estimated-but-ingested signals use quality flag 2, not the
  `derived` enum.

---

### [2026-07-28] Acquisition file `synthetic_ai_data.csv` has no temporal structure

- **Signal(s)**: all — `INA_V`, `INA_mA`, `INA_mW`, `D4`, `D5`, `D6`, `D120`, `D8116`.
- **Issue**: The supplied acquisition file (50 000 rows, 1.005 s period, 13.96 h)
  is **statistically indistinguishable from white noise on every channel**.
  Measured lag-{1,2,5,10,25,50} autocorrelations peak at |r| = 0.0176 (`INA_V`);
  every other channel is below 0.013. Cross-channel correlations are ~0 except
  the `INA_mW = INA_V x INA_mA` identity below. Each row is an independent draw,
  not a trajectory.
- **Impact**: **Severe if used directly.** Both consumers of this data learn
  `x[k] -> x[k+1]` structure:
  - the LSTM anomaly model is a reconstruction model over a 50-step window;
  - the MPC plant identification fits `x[k+1] = A x[k] + B u[k]`.
  On i.i.d. data the best possible fit for both is "predict the mean". They
  would train, converge, export, and pass every existing test while having
  learned nothing. Nothing in the pipeline would have caught this.
- **Resolution**: The file is treated as a **feature-schema and
  engineering-range reference only**. `preprocessing/profile_raw_source.py`
  measures its columns, ranges, discrete command levels, sampling period and
  autocorrelation, and emits `reports/raw_feature_profile.{json,md}` with
  `usable_as_training_timeseries: false`.
  `preprocessing/synthesize_dataset.py` then generates the actual training
  series from a documented plant model, drawing setpoints from the *observed*
  discrete command alphabet and bounding signals to the *observed* ranges.
  Generated lag-1 autocorrelations: speed 0.998, current 0.983, temp 0.999,
  voltage 0.829. See DECISION_LOG.md [2026-07-28].
- **Quality flag**: n/a (the raw file is never ingested).
- **Status**: **OPEN** — resolved only by logging genuine PLC data. Everything
  downstream is calibrated to the ranges of a file whose *dynamics* are
  invented. Re-run profile + identification on real logs before commissioning.

### [2026-07-28] Dead channels `D4`, `D5`, `D6`

- **Signal(s)**: `D4` (status word), `D5` (alarm word), `D6` (spare).
- **Issue**: constant `0` across all 50 000 rows — zero variance.
- **Impact**: A zero-variance feature contributes nothing and makes the
  `StandardScaler` divide by a zero scale (guarded, but the column is still dead
  weight in the input layer).
- **Resolution**: mapped in `raw_source_mapping.yaml` with
  `dead_in_source: true` and excluded from the model feature set. `D4`/`D5` keep
  canonical names (`operation_mode`, `alarm_code`) so they can be re-enabled
  once the PLC actually populates them; `D6` is unassigned.
- **Quality flag**: n/a (not ingested).
- **Status**: **OPEN** — confirm at commissioning whether these registers are
  genuinely unused or simply were not being polled during acquisition.

### [2026-07-28] `INA_mW` is not an independent channel

- **Signal(s)**: `INA_mW`.
- **Issue**: `INA_mW = INA_V x INA_mA` with a median relative error of 0.26%
  (99th percentile 0.65%) across all 50 000 rows — it is the INA219's on-chip
  power register, i.e. the product of the other two, not a separate measurement.
- **Impact**: Ingesting it as a third measured channel would feed the model the
  same information twice under two names, inflating the apparent input
  dimensionality and biasing any feature-importance analysis in the thesis.
- **Resolution**: mapped as `role: redundant_derived`. The canonical signal
  `power_w` is **computed** by `derive_signals.py` as `voltage_v * current_a`
  rather than ingested. Test `test_power_w_is_exactly_voltage_times_current`
  pins the identity.
- **Quality flag**: 2 (derived).
- **Status**: **Resolved**.

### [2026-07-28] `system_parameters.yaml` described hardware ~50x larger than the rig

- **Signal(s)**: `current_a`, and every quantity derived from it.
- **Issue**: `system_parameters.yaml` held representative values for a 1.5 kW /
  1800 RPM industrial servo (`rated_current_a: 12.0`, `no_load_current_a: 1.2`,
  `Kt: 0.65`, `max_safe_current_a: 18.0`). The acquisition file shows an INA219
  reading **0-14 V and 20-250 mA** (<= 3.5 W total) with an encoder register
  topping out at **659 RPM**. A 12 A servo cannot produce a 250 mA current trace.
- **Impact**: `load_torque_est_nm = Kt * max(I - I_no_load, 0)` evaluated to
  **exactly 0 for every sample** on this rig, because every measured current
  (<= 0.25 A) is below the configured no-load current of 1.2 A. That silently
  zeroed one of the seven LSTM features and the torque input to any downstream
  analysis. The MPC current constraint (`I_max = 10 A`) and the safety limit
  (18 A) were likewise ~40-60x above anything the hardware can reach, making
  both inert.
- **Resolution**: `system_parameters.yaml` re-derived from the measured ranges
  (`Kt = 0.1736` from `V_nom / omega_rated`, `no_load_current_a = 0.02`,
  `rated_current_a = 0.25`, `rated_speed_rpm = 660`, `max_safe_current_a = 0.30`).
  Superseded servo values are preserved in a comment block in that file.
  Safety-relevant limits changed — logged in SAFETY_AUDIT_LOG.md [2026-07-28].
- **Quality flag**: n/a (configuration, not data).
- **Status**: **OPEN** — the derivation is from observed data ranges, not a
  motor datasheet. Confirm `Kt`, `rated_torque_nm` and both safety limits
  against the nameplate at commissioning (OPEN_QUESTIONS #9-#14, #34).

### [2026-07-28] `tracking_error_integral_rpm_s` saturated as a plain sum

- **Signal(s)**: `tracking_error_integral_rpm_s`.
- **Issue**: First implemented as a clamped running sum of
  `tracking_error_rpm * dt`. On a loaded conveyor the tracking error has a
  persistent non-zero mean (measured **+23.9 RPM**: the belt always lags its
  command by the load droop), so the sum is a random walk *with drift* — it runs
  to the clamp and stays. Measured on the first 50 000-sample build: **93.7% of
  samples pinned at the clamp**, 3 890 distinct values out of 50 000.
- **Impact**: A near-constant column. The feature contributed no information
  while occupying an input slot and, being one of the largest-magnitude inputs,
  dominated the z-scaling of the window. Same failure class as the
  `load_torque_est_nm` zeroing above: silently degenerate, no error raised.
- **Resolution**: Changed to a **leaky** integrator,
  `I[k] = I[k-1]*exp(-dt/tau) + e*dt` with `tau = error_integral_tau_s = 60 s`,
  which is what a real anti-windup PID does. Steady state under constant error
  `e` is `e*tau`, so the feature now measures *how badly and how persistently*
  the loop is missing rather than how long the run has been going. The clamp is
  retained as a hard backstop. After the fix: range 28.4 to 18 244 (clamp
  66 000), modal value 0.00% of samples. Pinned by
  `test_error_integral_does_not_saturate_under_biased_error`.
- **Quality flag**: 2 (derived).
- **Status**: **Resolved**.

### [2026-07-28] `load_torque_est_nm` is exactly collinear with `current_a`

- **Signal(s)**: `load_torque_est_nm`, `current_a`.
- **Issue**: `load_torque_est_nm = Kt * max(I - I_no_load, 0)`. On this rig every
  measured current exceeds `no_load_current_a` (0.02 A), so the `max()` never
  clips and the signal is an exact affine function of current:
  `0.1736 * (I - 0.02)`. Measured Pearson correlation **1.0000**.
- **Impact**: One of the twelve LSTM inputs carries zero information beyond
  `current_a`. Costs a little model capacity; more importantly, any
  feature-importance analysis in the thesis would split credit arbitrarily
  between the two and appear to show torque mattering independently.
- **Resolution**: **Kept deliberately**, not removed. It predates this work (part
  of the original seven-feature contract), appears in the advisory JSON's
  `current_state` block, and becomes genuinely independent on hardware that can
  operate below no-load current. The redundancy is documented here instead.
  Related but distinct: `power_w` correlates 0.9973 with `current_a` because the
  bus voltage is nearly constant — that pair is *not* exactly collinear and
  separates under a supply sag, so `power_w` earns its slot.
- **Quality flag**: 2 (derived).
- **Status**: **OPEN (accepted)** — revisit if feature-importance results are
  reported in the thesis.

---

## [2026-08-04] `ai_training_data4.csv` — issues found and handled

The file is **trainable** (unlike its predecessor), but it needs five specific
repairs before use. Each is implemented in `preprocessing/ingest_bench_csv.py`
and declared in `raw_source_mapping.yaml: ingestion`.

| # | Issue | Evidence | Handling |
|---|---|---|---|
| 1 | **Clock wraps every 60 min.** Timestamps are elapsed `MM:SS.f` with no hour field. | 8 rollovers; a raw parse runs backwards 8 times. | Unwrap by adding 3600 s on every negative jump. |
| 2 | **Sampling is irregular.** | dt min 0.50 s, p50 0.60 s, p99 1.20 s, max 9.20 s; 7 gaps > 2 s (49 s lost). | Resample to a uniform 1 Hz grid (bin mean; register by bin median). Never upsample. 280 empty bins (1.01%), forward-filled ≤ 5 s, 35 rows dropped. |
| 3 | **The command register is not an RPM setpoint.** It commands motor voltage and saturates at the rail. | reg 2906 → 5.23 V/191 RPM … 3314 → 24.69 V/979 RPM, then flat. The configured linear scale (0.161172 rpm/count) caps the "setpoint" at 621 RPM for a motor reaching 1082 RPM. | Replaced by a measured 13-anchor piecewise lookup. |
| 4 | **25% of apparent setpoint changes are read glitches.** | `cmd_register == 0` occurs 40× on the 1 Hz grid; 10 of those have speed > 100 RPM at the same instant, e.g. `3506 → 0 → 3506` in 1.6 s with speed holding at 982 RPM. | Zero-runs shorter than 5 s while speed > 100 RPM are repaired to the previously held value and flagged quality 2. Measured: 7 glitch runs, 9 samples. The 4 genuine commanded stops are preserved. |
| 5 | **Raw current is mostly measurement noise.** | acf(1) = 0.205 at the native rate; 0.986 after a 15 s trailing mean. | Raw channel kept for fast transients; `current_lp15_a` added as the load-carrying component and used as the MPC state. |

**Limitation recorded, not fixed — thin excitation.** 20 distinct register
values but only 13 with a real dwell; one level (3854) covers 49.6% of the file;
roughly 10 genuine operating-point steps, most inside a single 7-minute manual
burst. This is adequate for a static gain map and a first-order lag and
**marginal for state-space identification** — it is what forced the blocked
train/val split (DECISION_LOG [2026-08-04]). The next acquisition should include
a deliberate multi-level step or PRBS sequence spread across the run.

**Also noted**: the register→speed anchors are non-monotonic above the
saturation knee (3711 → 988.6 RPM but 3854 → 971.1 RPM). This is real plateau
scatter, not a command response; per-level means are kept deliberately so
`tracking_error_rpm` is centred on zero within each level.

---

## [2026-08-08] `ai_training_data6.csv` + `ai_training_data7.csv`

Both files **pass** the trainability gate (`profile_raw_source.py` →
`temporally_structured: true`; speed acf(1) = 0.9995 / 0.9997).

### Fixed by this acquisition

**Excitation coverage — the [2026-08-04] complaint is resolved.** data4 had ~10
genuine steps with one level covering 49.6% of the file. These files sweep the
register 2780→3200 in 1-count steps held 15 s (file 6) / 26 s (file 7): 834
distinct levels, 832 transitions, and every 10-count bin carries ~310 settled
samples. The static gain map is now measured across the whole operating range
instead of extrapolated from 13 anchors. Plant ID improved accordingly —
val R² speed 0.9665 → **0.9999**, current 0.9815 → **0.9806** (both pass).

### New issue #1 — the sweeps are unidirectional. **Not fixed.**

832 register transitions and **zero** decreases. The plant is only ever observed
accelerating. The identified `A, B` therefore describe deceleration purely by
the assumption of linearity, which this data cannot test; friction and load
torque are not symmetric on a real conveyor, so expect the model to be
optimistic on the way down. Recorded as OPEN_QUESTIONS #40.

**Next acquisition must include down-steps**, ideally a PRBS or an up-and-down
staircase. This is now the single biggest gap in the dataset.

### New issue #2 — `INA_W` is not an independent channel

`INA_W == INA_V * INA_A` to within 5e-5 W over both files (corr = 1.000000);
the profiler flags it automatically. It is mapped to `canonical_name: null` and
never ingested. The canonical `power_w` is computed by `derive_signals` from
voltage and current, as before. Ingesting the logger's copy would have put the
same quantity in the feature set twice under two provenances.

### New issue #3 — the command calibration changed between acquisitions

Register ~3200 gave 20.63 V / 809 RPM on data4 and gives 23.94 V / 964 RPM here,
and data4's saturation knee (3314) is never reached. Nobody has explained why
the drive scaling differs. Until it is explained, **no calibration may be
carried across acquisitions** — it must be re-measured per file set.
OPEN_QUESTIONS #39.

### New issue #4 — the lookup clamps silently outside 2780–3200

`build_setpoint` uses `np.interp`, which clamps rather than extrapolating. A
future file commanding 3500 will read as 964 RPM with no error raised. Pinned by
`test_setpoint_clamps_above_the_measured_register_range` so the behaviour is at
least documented and intentional.

### New issue #5 — sampling holes are larger than before

`ai_training_data7.csv` contains a **212 s** hole (25 gaps > 2 s, 418.6 s lost
in total); file 6 loses 49.6 s over 6 gaps; the two files are 997 s apart. After
resampling, the series is 18 contiguous segments, only 5 of which are longer
than the 50-sample window. This is handled — `datasets/splitting.py` keeps
windows and transition pairs off the gaps — but it costs usable data: 16 854
rows over 4.79 h versus 27 688 over 7.70 h from data4.

### Carried over, still true

Raw `current_a` remains noise-dominated at the native rate (acf(1) = 0.33 /
0.23), so `current_lp15_a` is still required. The rig still has no temperature
sensor. All detection metrics remain `synthetic_overlay_on_real_baseline` — no
real fault has ever been recorded on this rig.

### New issue #6 — the detector alarms on any legitimate command change. **Not fixed.**

Measured on the deployed model set (2026-08-08), starting from register 3005
(484 RPM), peak reconstruction MSE against a warning threshold of 0.992:

| command change | over 2 s | 5 s | 10 s | 20 s | 40 s |
|---|---|---|---|---|---|
| +5 counts (+8 RPM) | 0.65 | 0.18 | 0.12 | 0.10 | 0.09 |
| +10 counts (+17 RPM) | **3.60** | 0.54 | 0.29 | 0.23 | 0.21 |
| +20 counts (+48 RPM) | **43.9** | **14.9** | **1.81** | **1.38** | **1.29** |
| +80 counts (+209 RPM) | **461** | **152** | **65.1** | **24.3** | **22.9** |

Bold = above the warning threshold, i.e. a **false alarm on normal operation**.

**Cause — a direct consequence of how the sweeps were recorded.** Training data
changes the register by 1 count every 15–26 s, i.e. roughly **2 RPM per step**.
The model has never observed a large or fast operating-point change, so any
realistic manual speed change is out of distribution and reconstructs badly.
This is the dwell structure of the acquisition, not a modelling error.

**Operational envelope this implies**: the model only tolerates command changes
of **≤ ~17 RPM made over ≥ 5 s**. Everything larger alarms.

**What still distinguishes a real fault**: duration. A legitimate change alarms
for ~10–20 s and then settles back to `normal` once the window refills; a real
fault holds. Measured: legitimate 3005→3195 step peaks at score 1.0 and returns
to 0.16 by t=20 s, while the same command with the drive not responding stays at
score 1.0 / MSE 86.9 indefinitely.

**Consequences**
- A demo must either hold the command steady, or change it in ≤ 10-count steps
  spaced over ≥ 5 s, or the alarm shown is the model's own blind spot.
- Any deployment needs either a hold-off on command transitions or training data
  containing real step changes. The latter is the correct fix and folds into
  OPEN_QUESTIONS #40 — the next acquisition needs steps and reversals, not only
  a fine monotonic ramp.
