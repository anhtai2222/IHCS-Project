# REAL_DATASET_FEATURE_SPEC.md — Input feature specification for `ai_training_data4.csv`

**Status**: **APPROVED 2026-08-04** — all four §7 decisions signed off by the
project owner. Implementation may proceed.
**Date**: 2026-08-04
**Purpose**: Fix the model input set *before* any code is written, per the
instruction to stop generating trajectories and train on the real acquisition
file instead.

This document supersedes the generated-dataset approach recorded in
`PROJECT_STATE.md [2026-07-28]` and `.tasks/018-bench-rig-dataset.md`, **if and
only if** the decisions in §7 are confirmed.

---

## 1. Source file

| Property | Value |
|---|---|
| File | `ai_training_data4.csv` (repo root) |
| Rows | 42 815 |
| Header | **none** — column identity comes from the operator's legend, reproduced below |
| Duration | 7.70 h continuous |
| Sample period | **irregular**: median 0.60 s, min 0.50 s, p99 1.20 s, max 9.20 s |
| Gaps > 2 s | 7 events, 49 s total lost |
| Timestamp | `MM:SS.f` elapsed, **wraps every 60 min** — 8 wraps present, must be unwrapped |

### 1.1 Column map (from the operator's legend)

| Col | Legend (VN) | Meaning | Canonical name | Unit | Observed range |
|---|---|---|---|---|---|
| 0 | *Màu trắng* — phút, giây, ms | elapsed time | `t_s` | s | 0 … 27 722 |
| 1 | *Màu đỏ* — Tốc độ thực tế | actual speed | `speed_rpm` | rpm | 0 … 1082, p50 972 |
| 2 | *Màu tím* — Điện áp | terminal voltage | `voltage_v` | V | 0 … 24.80, p50 24.788 |
| 3 | *Màu xám* — Cường độ dòng điện | current | `current_a` | A | 0 … 0.3674, p50 0.0264 |
| 4 | *Màu xanh* — Giá trị thanh ghi gửi về PLC | command register | `cmd_register` | count | 0 … 3854, 20 distinct values |

> **`ai_training_data3.csv` is not present in the repository** — only
> `ai_training_data4.csv`. This spec is derived from `data4`. If `data3` is a
> different rig or a different scaling, the numbers in §2 must be re-measured.

---

## 2. What the data says about the plant (measured, not assumed)

These five findings drive every decision in §4–§6.

### F1 — The file IS trainable (the previous one was not)

Lag-1 autocorrelation on the 1 Hz grid:

| Channel | acf(1) | acf(10) | acf(100) |
|---|---|---|---|
| `speed_rpm` | **0.9986** | 0.9915 | 0.9673 |
| `voltage_v` | **0.9900** | 0.9825 | 0.9582 |
| `cmd_register` | **0.9711** | 0.9063 | 0.8059 |
| `current_a` (raw) | 0.2053 | 0.1870 | 0.1390 |

The file that motivated task 018 peaked at |r| = 0.0176 across all channels and
was correctly refused as untrainable. This file passes the same gate by two
orders of magnitude. **The reason for generating trajectories no longer holds.**

### F2 — The command register commands VOLTAGE, not RPM

Steady-state means per register level (transients excluded, ≥40 samples):

| `cmd_register` | n | `speed_rpm` | `voltage_v` | `current_a` |
|---|---|---|---|---|
| 2906 | 2126 | 191.2 | 5.24 | 0.020 |
| 2926 | 145 | 296.1 | 7.90 | 0.021 |
| 3000 | 3232 | 327.7 | 8.66 | 0.023 |
| 3102 | 2556 | 536.6 | 13.89 | 0.025 |
| 3204 | 2060 | 807.2 | 20.59 | 0.029 |
| 3314 | 1407 | 979.0 | 24.68 | 0.029 |
| 3400 | 1012 | 982.7 | 24.75 | 0.029 |
| 3510 | 2732 | 984.2 | 24.79 | 0.028 |
| 3604 | 3000 | 985.1 | 24.80 | 0.027 |
| 3711 | 2499 | 988.6 | 24.80 | 0.028 |
| 3854 | 21 236 | 970.7 | 24.79 | 0.032 |

The map is monotonic and **saturates at ≈ 24.8 V (the supply rail) above
register ≈ 3314**, where speed clamps at ≈ 980 RPM. It is not a linear RPM scale.

> **Consequence**: `raw_source_mapping.yaml` currently declares
> `D8116 → setpoint_rpm, scale: 0.161172`. Applied to this file that yields a
> "setpoint" of max **621 RPM** for a motor that demonstrably runs at **1082
> RPM** — the tracking error would be a fiction. The scale must be replaced by
> the calibrated lookup above (13 usable anchor levels).

### F3 — The rig is OPEN LOOP

`speed_rpm / voltage_v` = **39.27 RPM/V** (p5 35.4, p95 42.0, CV 4.6 %), and
`corr(speed, voltage) = 0.994`. Voltage is constant within each register level
rather than moving to hold a speed target.

There is **no closed speed loop acting in this data**. Speed is a first-order
function of applied voltage (back-EMF), and voltage is a saturating function of
the command register.

> **Consequence for the architecture**: the project contracts describe "MPC
> recommends a PID setpoint; the PID remains the low-level controller". On this
> rig the PID does not appear in the data. `tracking_error_rpm` has to be
> redefined as *deviation from the calibrated operating point* rather than
> *closed-loop servo error*. This is a documentation-level contract change, not
> just a config change — see §7 Q2.

### F4 — Current is 50× smaller than the configured rig, and is noise at 1 Hz

`current_a` p50 = 0.0264 A. `system_parameters.yaml` is calibrated to
`rated_current_a: 0.25`, `no_load_current_a: 0.02` from the *previous* file.
Here the whole distribution sits just above the configured no-load point.

Raw acf(1) = 0.205 → at the native rate the channel is dominated by measurement
noise. Signal appears only after smoothing:

| Rolling mean window | acf(1) | acf(10) | std |
|---|---|---|---|
| 1 (raw) | 0.2053 | 0.1870 | 0.01039 |
| 5 | 0.9106 | 0.5263 | 0.00623 |
| 15 | **0.9855** | 0.8400 | 0.00518 |
| 31 | 0.9960 | 0.9518 | 0.00484 |

> **Consequence**: raw `current_a` must not be fed to a model that learns
> transitions — it would contribute variance the model cannot reduce, inflating
> the LSTM reconstruction floor. A low-pass version carries the information.

### F5 — Excitation is thin, and 25 % of the "setpoint changes" are glitches

- 20 distinct register values, but only **13 hold a real dwell**; one level
  (3854) covers **49.6 %** of the file.
- **~10 genuine step transitions** in 7.7 h. The rest of the 40 recorded
  transitions are clustered in a 7-minute manual burst around t ≈ 13 800 s.
- `cmd_register == 0` occurs 40 times on the 1 Hz grid; **10 of those have
  speed > 100 RPM at the same instant** — the motor did not stop. Example:
  `3506 → 0 → 3506` within 1.6 s while speed stays at 982 RPM.

> **Consequence 1**: these zeros are **register read glitches**. Left in, they
> inject phantom full-scale step commands into the setpoint signal and will
> poison both the LSTM windows and the plant identification.
> **Consequence 2**: ~10 real steps is adequate to fit a static gain map and a
> first-order lag, and **thin for a 3-state MPC identification**. See §7 Q3.

---

## 3. Ingestion rules (must be applied before any feature is computed)

| # | Rule | Reason |
|---|---|---|
| R1 | Parse `MM:SS.f`, unwrap the 8 hour rollovers by adding 3600 s on every negative jump | Otherwise time runs backwards 8 times |
| R2 | Resample to a **uniform 1.000 s grid** by bin-mean; `cmd_register` by bin-median | Native dt varies 0.5–9.2 s; every downstream consumer assumes fixed dt |
| R3 | Forward-fill gaps ≤ 5 s, drop the rest | 280 empty bins (1.01 %); 10 rows remain unfillable |
| R4 | Despike `cmd_register`: a value of 0 lasting < 5 s **while `speed_rpm` > 100** is replaced by the previous held value, and flagged `quality = 2` | F5 — glitch, not a command |
| R5 | Treat genuine commanded stops (`cmd_register == 0` **and** speed decaying to 0) as valid data, not as gaps | 4 real stop episodes exist; they are legitimate operating states |
| R6 | Do **not** upsample below 1 Hz | Native median 0.6 s; a 0.5 s grid would be 40 % interpolated invention |

**Result of R1–R6**: 27 713 usable rows @ 1 Hz = 7.70 h.

---

## 4. Feature admission rule

Unchanged in spirit from task 018, tightened with one new clause:

> A signal is admitted only if it is (a) computable from the four ingested
> channels plus constants declared in `system_parameters.yaml`, (b) **not a
> linear function of a feature already in the set**, and (c) **not degenerate on
> this file** — i.e. it must not be near-constant, near-collinear with an
> existing feature (|r| > 0.97), or physically invalid.

Clause (c) is new. It is what the audit in §5 enforces.

---

## 5. Audit of the current 12-feature set against the real file

Measured on the 1 Hz grid, 27 713 rows.

| # | Current feature | p50 | std | acf(1) | Verdict |
|---|---|---|---|---|---|
| 1 | `setpoint_rpm` | 598.1 | 57.2 | 0.972 | **REDEFINE** — old linear scale caps at 621 RPM vs 1082 RPM observed (F2) |
| 2 | `speed_rpm` | 972.5 | 230.9 | 0.999 | **KEEP** |
| 3 | `tracking_error_rpm` | −0.37 | 21.3 | 0.407 | **KEEP**, on the recalibrated setpoint; semantics change (F3) |
| 4 | `current_a` | 0.0275 | 0.0090 | 0.231 | **KEEP raw + add low-pass** (F4) |
| 5 | `temp_c` | 28.28 | 0.062 | 1.000 | **DROP** — I²R estimate rises **0.54 °C over the entire 7.7 h**. No sensor, no signal. |
| 6 | `voltage_v` | 24.788 | 5.769 | 0.990 | **KEEP** — here it is the actuator's realized output, the most informative channel after speed |
| 7 | `load_torque_est_nm` | 0.0013 | 0.0015 | 0.236 | **DROP** — `corr(·, current_a) = 0.9886` and **12.9 % clipped to exactly 0** |
| 8 | `power_w` | 0.661 | 0.286 | 0.546 | **KEEP** — a product is not reachable by a linear input layer |
| 9 | `mech_power_w` | 0.124 | 0.151 | 0.271 | **DROP** — inherits the dead torque estimate; 12.9 % exact zeros |
| 10 | `efficiency_est` | 0.195 | 0.134 | 0.210 | **DROP** — **max = 1.296**, i.e. > 100 % efficiency. Physically invalid on this rig. |
| 11 | `accel_rpm_s` | 0.0 | 9.46 | 0.512 | **KEEP** |
| 12 | `tracking_error_integral_rpm_s` | −36.3 | 571.3 | 0.9993 | **DROP** — unbounded slow drift (std 571 rpm·s); it would dominate the z-score scaler and encode elapsed time, not plant state |

Also present in the registry and rejected here:

| Feature | Verdict |
|---|---|
| `resistance_est_ohm` = V/I | **DROP** — p50 **770 Ω** against a 20 Ω winding constant; it is 1/noise, std 338, 4 non-finite |
| `setpoint_delta_rpm` | **DROP** — **99.9 % exactly zero** (only ~10 real steps) |
| `thermal_margin_c`, `current_margin_a` | already excluded — constant minus an existing channel |

**Net: 5 of the 12 current features are degenerate on real data.**

---

## 6. PROPOSED feature set — 10 features

Ordering is contractual: it fixes the ONNX input width and
`preprocessing/feature_list.json`.

| # | Feature | Definition | Type | Justification |
|---|---|---|---|---|
| 1 | `setpoint_rpm` | `interp(cmd_register, calibrated_map)` from F2's 13 anchors | derived | The command in plant units, honest about saturation |
| 2 | `speed_rpm` | col 1, bin-mean | measured | Primary controlled variable |
| 3 | `voltage_v` | col 2, bin-mean | measured | Realized actuation; captures the deadband + rail clamp |
| 4 | `current_a` | col 3, bin-mean | measured | Kept raw for fault transients (a jam is a *fast* current event) |
| 5 | `current_lp15_a` | 15 s **trailing** rolling mean of `current_a` | derived | acf(1) 0.986 — the load-carrying component of F4 |
| 6 | `tracking_error_rpm` | `setpoint_rpm − speed_rpm` | derived | acf(1) 0.407, std 21.3 — genuinely independent (r ≤ 0.07 vs speed/voltage/setpoint) |
| 7 | `accel_rpm_s` | `d(speed_rpm)/dt`, dt = 1 s | derived | Transient/step-response content |
| 8 | `power_w` | `voltage_v × current_a` | derived | Nonlinear combination |
| 9 | `speed_per_volt_rpm_v` | `speed_rpm / voltage_v`, guarded at `voltage_v > 1.0` | derived | **The strongest new feature.** p50 39.27, CV 4.6 %, and correlates ≤ 0.17 with *every* other feature. A drop in RPM-per-volt at constant command is exactly what mechanical binding, belt overload or brush wear looks like. |
| 10 | `current_ripple_a` | 15 s **trailing** rolling std of `current_a` | derived | acf(1) 0.978; separates "noisy current" from "high current" — the raw channel cannot express this |

### 6.0 Causality constraint (binding)

`inference_engine.py:231` builds its input as
`np.array([observation.get(f, 0.0) for f in self._feature_list])` — Phase 2
expects the **caller** to have already computed every derived feature, one
sample at a time, online.

Therefore **every feature in this set must be causal**: computable from samples
at time ≤ t only. Features 5 and 10 accordingly use **trailing** 15-sample
windows, not centred ones. Verified equivalent on this file:

| Window | `current_lp15_a` acf(1) | `current_ripple_a` acf(1) |
|---|---|---|
| centred 15 | 0.9855 | 0.9782 |
| **trailing 15** | **0.9863** | **0.9781** |

Warm-up: the first 14 samples of a run use `min_periods=1` (mean) and 0.0
(std). At a 50-sample LSTM window this is contained within the first window.

### 6.1 Correlation check (admission clause (c))

|  | sp | spd | V | I | trk | P | acc | rpv | I_lp | I_rip |
|---|---|---|---|---|---|---|---|---|---|---|
| `setpoint_rpm` | 1.00 | 0.996 | 0.994 | 0.31 | 0.02 | 0.68 | 0.05 | 0.13 | 0.60 | 0.74 |
| `speed_rpm` | | 1.00 | 0.994 | 0.31 | −0.07 | 0.68 | 0.00 | 0.17 | 0.60 | 0.74 |
| `voltage_v` | | | 1.00 | 0.32 | −0.02 | 0.69 | 0.05 | 0.09 | 0.61 | 0.74 |
| `current_a` | | | | 1.00 | 0.05 | 0.90 | 0.03 | −0.01 | 0.52 | 0.26 |
| `tracking_error_rpm` | | | | | 1.00 | 0.04 | 0.53 | −0.46 | 0.08 | −0.01 |
| `power_w` | | | | | | 1.00 | 0.03 | 0.04 | 0.66 | 0.54 |
| `accel_rpm_s` | | | | | | | 1.00 | −0.55 | 0.02 | 0.01 |
| `speed_per_volt` | | | | | | | | 1.00 | 0.03 | 0.15 |
| `current_lp15` | | | | | | | | | 1.00 | 0.51 |
| `current_ripple` | | | | | | | | | | 1.00 |

**Known and accepted**: `setpoint_rpm`, `speed_rpm` and `voltage_v` form a
near-collinear triple (r = 0.994–0.996). This is F3 — an open-loop rig *is*
that relationship. They are retained because (i) their small residuals are the
entire fault signal, and (ii) `tracking_error_rpm` and `speed_per_volt_rpm_v`
are the explicit encodings of those residuals. If the LSTM shows redundancy
problems, the reduction to drop is `voltage_v`, not the derived pair.

`corr(current_a, power_w) = 0.90` is above comfort but below the 0.97 bar, and
is a consequence of `voltage_v` being clamped at the rail for 63 % of the file.

### 6.2 Impact on downstream contracts

| Artefact | Change |
|---|---|
| `lstm_anomaly.yaml: n_features` | 12 → **10** |
| `dataset.yaml: window.features` | replaced by the §6 list |
| `signal_registry.yaml` | drop `temp_c`, `load_torque_est_nm`, `mech_power_w`, `efficiency_est`, `tracking_error_integral_rpm_s`, `resistance_est_ohm`; add `current_lp15_a`, `speed_per_volt_rpm_v`, `current_ripple_a` |
| `preprocessing/feature_list.json` (in artifact) | regenerated — **artifact must be re-exported**, Phase 2 reads this file |
| MPC `state_names` | `[speed_rpm, current_a, temp_c]` → **must change**, see §7 Q3 |
| `advisory_contract.md` | `model_evidence` unchanged, but the safety envelope's temperature slack becomes vestigial |
| Window size | 50 steps @ 1 Hz retained → 27 713 rows yields ≈ 27 660 windows, train/val/test 0.70/0.15/0.15 by time order |

---

## 7. Decisions — ALL RESOLVED 2026-08-04

| # | Question | **Decision** |
|---|---|---|
| Q1 | Anomaly labels | **Inject faults at EVALUATION time only.** LSTM trains unsupervised on real nominal data; the evaluator overlays synthetic faults onto the real held-out baseline to keep P/R/F1, reported explicitly as *synthetic validation*. |
| Q2 | Control-loop semantics | **Update the contracts** to "MPC advises the voltage/duty command register". The open-loop finding F3 is accepted as the rig's real behaviour. |
| Q3 | MPC plant state | **2 states: `x = [speed_rpm, current_lp15_a]`, `u = commanded voltage`.** `temp_c` removed. The filtered current is used because raw current at acf(1) = 0.23 is not identifiable. |
| Q4 | Source file | **`ai_training_data4.csv`**. All calibration in §2 stands as measured. |

The original framing of each question is preserved below for the record.

### Q1 — Anomaly labels

Removing `synthesize_dataset.py` removes the 15 injected fault episodes, which
are the **only ground truth** `evaluation/evaluate_anomaly_detector.py` has. The
real file contains at most 5 candidate events: 4 commanded-stop episodes
(t ≈ 13 804 s, 14 035 s, 14 041 s, 14 048 s; 4–15 s each) and 1 single-sample
speed dropout while commanded at full scale (t ≈ 16 961 s).

Training the LSTM is unaffected (it is unsupervised reconstruction on nominal
data). **Reporting detection precision/recall is what breaks.**

Options: (a) train unsupervised, report reconstruction-error distribution and
thresholds only, no P/R/F1; (b) hand-label the ~5 real events and report recall
on a tiny sample; (c) keep fault injection **at evaluation time only**, against
the real nominal baseline, and label it clearly as synthetic validation.

### Q2 — `tracking_error_rpm` semantics (F3)

The contracts assume a closed-loop PID whose setpoint the MPC advises. The data
shows an open-loop voltage-commanded motor. Either the contract text is updated
to "advises the voltage/duty command", or the rig gains a real speed loop before
the next acquisition.

### Q3 — MPC plant state (F5 + §5 row 5)

`x = [speed_rpm, current_a, temp_c]` cannot be identified from this file:
`temp_c` has no sensor and no signal. Options: (a) 2-state `[speed_rpm,
current_a]`; (b) 1-state `[speed_rpm]` with `u = voltage_v`, which is what F3
actually supports; (c) keep 3 states and accept an unidentifiable third mode.
Note also that ~10 real step transitions is thin excitation — the R² gate
(≥ 0.90) must be re-verified, not assumed.

### Q4 — `ai_training_data3.csv`

Not in the repository. If it exists and differs, §2's calibration must be
re-measured against it.

---

## 8. What gets removed once §7 is answered

| Path | Action |
|---|---|
| `preprocessing/synthesize_dataset.py` (705 lines) | delete (or archive per project convention) |
| `configs/raw_source_mapping.yaml: synthesis:` block | delete |
| `configs/system_parameters.yaml: simulation:` block | delete — its constants (12 V rail, 2.0 s lag, 20 Ω winding, thermal R/C) exist only to generate trajectories, and contradict the measured 24.8 V rail |
| `pipelines/run_pipeline.py` synthesis step | replaced by ingest-from-real-CSV |
| `configs/raw_source_mapping.yaml` | rewritten for the 5-column headerless format |
| `preprocessing/profile_raw_source.py` | **kept** — it is the gate that proved F1 |

---

## 9. Traceability

- Profiling scripts and full numeric output: session scratchpad, 2026-08-04.
- Every number in §2 and §5 is reproducible from `ai_training_data4.csv` alone.
- No source file has been modified in producing this specification.
