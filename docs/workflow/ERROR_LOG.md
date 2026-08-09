# ERROR_LOG.md — IHCS Errors, Failures, and Mismatches

_Append-only. Add new entries at the bottom._

---

## Entry Template
```
### [YYYY-MM-DD] Error Title
- **Stage/Task**: Which task this occurred in.
- **Command/Action**: What was attempted.
- **Error**: What failed.
- **Resolution**: How it was resolved (or OPEN if unresolved).
- **Impact**: What was affected.
```

---

## Known Risks (pre-implementation)

### [2026-05-03] Repo/docs mismatch risk at project start
- **Stage/Task**: Stage 0 — Setup
- **Command/Action**: N/A (risk identified proactively)
- **Error**: The repo is new; all source files are stubs. No implementation exists yet. Any agent that reads this log before repo reality check should not assume any module is implemented.
- **Resolution**: Run `002-repo-reality-check` before implementing any runtime logic.
- **Impact**: All module paths listed in `README.md` and `PRD.md` are targets, not yet implemented.

---

### [2026-05-03] derive_signals not idempotent
- **Stage/Task**: Task 007
- **Command/Action**: Calling `derive_signals()` twice on same run_id
- **Error**: Inserts duplicate derived-signal rows (no primary key constraint on timeseries_samples prevents this).
- **Resolution**: Documented in test (test_idempotent_derivation). Callers must not call derive_signals twice on same run. Future fix: add a check before insert or add a unique constraint.
- **Impact**: Double-calling creates duplicate derived rows; downstream stats will be skewed.

### [2026-05-03] Torque estimation silently skipped if Kt=[TBD]
- **Stage/Task**: Task 007
- **Command/Action**: Running derive_signals with Kt=[TBD] in system_parameters
- **Error**: `_float("Kt")` returns `None` when value is "[TBD]", so torque estimation block is skipped silently.
- **Resolution**: Documented; acceptable for skeleton phase. Must be addressed before real training.
- **Impact**: `load_torque_est_nm` will not be generated until Kt is set.

---

## New Entries
_Add below_

### [2026-07-28] `load_torque_est_nm` silently zero on the bench rig
- **Stage/Task**: Bench-rig dataset build — derived signals.
- **Command/Action**: `derive_signals` with the pre-2026-07-28
  `system_parameters.yaml` (1.5 kW servo placeholders) against INA219 data.
- **Error**: `load_torque_est_nm = Kt * max(current_a - no_load_current_a, 0)`
  with `no_load_current_a = 1.2 A` and measured currents <= 0.25 A evaluates to
  **exactly 0.0 for every sample**. No exception, no warning — one of the seven
  LSTM features was a constant zero column, and `mech_power_w`/`efficiency_est`
  built on it would have been zero too.
- **Resolution**: `system_parameters.yaml` recalibrated to the rig
  (`no_load_current_a = 0.02`, `Kt = 0.1736`). Related to the 2026-05-03 entry
  "Torque estimation silently skipped if Kt=[TBD]" — the same code path fails
  silently in a second way when the constants are present but wrong for the
  hardware.
- **Impact**: Any training run made against the old config had a dead feature.
  No such run had been executed on real data, so no released artifact is
  affected. Consider adding a constant-column guard to `build_lstm_dataset.py`.

### [2026-07-28] osqp hits `max_iter` when slack penalties are physically scaled
- **Stage/Task**: Bench-rig MPC configuration.
- **Command/Action**: `MPCController.compute()` with `rho_I = 5e7` (the value
  physics demands so the current slack competes with RPM^2 tracking cost).
- **Error**: `status = "maximum iterations reached"` -> `block_reason =
  "mpc_solver_error"` on states that are perfectly feasible (e.g. speed 600,
  current 0.20 A, temp 68 degC — both below the soft limits). Solve time
  20-22 ms, over the 10 ms Pi budget. Cause is Hessian conditioning: mixing
  RPM^2 with A^2 costs gives a condition number ~1e8.
- **Resolution**: swept `rho_I` over 1e3..5e7; selected `rho_I = 1e3 /
  rho_T = 1e2`, the largest pair where all 300 sampled real states and all 7
  edge states return `status = solved` (p95 1.36 ms, worst case 5.24 ms). The
  trade-off is documented in `models/cost_weights.json` and OPEN_QUESTIONS #35.
- **Impact**: Soft current/temperature constraints report violations but do not
  meaningfully enforce them. Not a safety regression — protection comes from the
  hard `u_max` bound, `safety_envelope.py` and Invariant 15. Proper fix is
  per-state scaling inside the QP, which is a safety-tier change.

### [2026-07-28] LSTM smoke tests would silently become full training runs
- **Stage/Task**: Bench-rig dataset build — test suite.
- **Command/Action**: `pytest Phase_1_PC_Training/tests/test_lstm_training.py`
  after a real dataset had been built.
- **Error**: `train_lstm_anomaly` only takes its synthetic smoke path when the
  `.npz` window files are **absent**. `_make_config` overrode `output_dir` but
  not `paths.train_windows`, so once `data/processed/train_windows.npz` existed
  the three "smoke" tests each started a 200-epoch run on 34 951 windows.
- **Resolution**: `_make_config` now also redirects `train_windows`/`val_windows`
  to non-existent paths, so the smoke branch is taken deterministically.
- **Impact**: Latent since the tests were written; only triggered once real data
  existed. Caught before it reached CI.

---

## [2026-08-05] Three defects found while producing the deployable artifact

### E1 — Evaluator scored the clean series against fault labels
**Symptom**: detector reported precision 0.509 / recall 0.052, apparently
useless, despite training converging normally.
**Cause**: `evaluate_anomaly_detector.py` loaded the cached
`test_windows.npz` (built from the CLEAN series) while reading labels from the
fault-injected copy; the `timeseries_csv` argument fed only `_series_row_count`.
Correct before 2026-08-04 — faults used to be written into the training series —
but decision Q1 moved injection to evaluation time and nothing re-pointed the
window source.
**Fix**: `_windows_from_series()` builds windows from the series under
evaluation, standardised with the train-fitted scaler.
**Lesson**: when data moves out of a cache's scope, the cache read is the thing
to re-check first. It failed silently and looked like a model problem.

### E2 — Window labels misaligned with the model's prediction target
**Symptom**: 1 502 faulty samples produced 2 204 positive windows (54% of the
test split); recall stayed low even after E1.
**Cause**: a window was labelled anomalous if ANY of its 50 samples was, but the
model reconstructs only the final timestep, so windows whose fault sat early and
whose target was nominal counted as misses.
**Fix**: label on the target timestep; keep whole-window overlap for episode
attribution only.
**Result of E1+E2**: fault/nominal ratio 1.25x → **52.4x**, F1 0.095 → 0.817.

### E3 — plc-app could never start (pre-existing, found during integration)
**Symptom**: `plc-app.service` runs `/opt/plc-app/main.py`; `main.py` line 25 did
`from ui.main_window import MainWindow`, but that module defines `HMIWindow`.
ImportError at startup, every boot.
**Fix**: `main.py` rewritten as a working entry point (starts the PLC/INA219
threads, builds the AI service, opens `HMIWindow`).

### E4 — `RDEPENDS python3-onnxruntime` had no provider
**Symptom (would-be)**: `bitbake plc-app` → "Nothing RPROVIDES
python3-onnxruntime". sstate-cache held `python3-onnxruntime:1.27.0` and
`downloads/onnxruntime.zip` existed, but no recipe remained on disk.
**Fix**: `python3-onnxruntime_1.27.0.bb` added to meta-localcustom, installing
the vendored prebuilt aarch64/cpython-313 tree, with an ABI guard that fails the
build loudly rather than shipping a package that imports and then crashes.

### E5 — [BUILD HOST] pseudo cannot track GNU tar 1.35's `*at()` syscalls

**Symptom**: `do_package` fails on arbitrary, unrelated recipes:
```
got *at() syscall for unknown directory, fd 4
unknown base path for fd 4, path include
tar: ./usr/include/nghttp2: Cannot mkdir: No such file or directory
```
Observed on `nghttp2`, `xcb-util`, `xcb-util-keysyms`, `xcb-util-wm`, `tslib`.

**Not caused by this project's changes.** Every affected recipe is an upstream
poky/meta-oe graphics or networking library; none is touched by the IHCS work.
`bitbake -c clean nghttp2 && bitbake nghttp2` reproduces it from a clean work
directory, and `bitbake -c cleansstate pseudo-native && bitbake pseudo-native`
does not fix it.

**Cause**: bitbake uses the HOST tar (`tmp/hosttools/tar -> /usr/bin/tar`,
GNU tar 1.35) because `tar-native` is listed in `ASSUME_PROVIDED`
(`meta/conf/bitbake.conf:223`). On this host (kernel 7.0.0, glibc 2.41) that tar
resolves paths through directory file descriptors that pseudo 1.9.0 does not
record, so pseudo cannot map them back to real paths and the copy into `${PKGD}`
collapses.

**Remedy attempted and REVERTED**: `ASSUME_PROVIDED:remove = "tar-native"` was
appended to `build/conf/local.conf` so poky would build its own tar instead of
using the host's. It did NOT fix the error — poky's own recipe is
`tar_1.35.bb`, i.e. the same version, so the tar version is not the
discriminating factor; pseudo's fd tracking is. `nghttp2` then packaged, but
`linux-libc-headers` failed with the identical message, confirming the change
only shuffled which recipe hit it first. `local.conf` has been restored to its
original contents.

**Still open. Options in order of effort:**
1. Build in a container with an older host userspace (Ubuntu 22.04-era
   glibc/tar). Most reliable, no poky changes.
2. Backport pseudo's `*at()` / `O_PATH` fd-tracking fixes onto `pseudo_git.bb`
   — this is the actual defect.
3. Replace the packaging copy with one that avoids tar's `*at()` path
   (`PACKAGE_...` override using `cp -a`), which is invasive and unsupported.

The distinguishing evidence for (2): the failure is in pseudo's path
resolution, not in tar's output, and it reproduces across tar 1.35 from two
different builds.

**Impact on the IHCS deliverables**: none of the source is affected. The recipe
`python3-onnxruntime_1.27.0.bb` parses (`bitbake-layers show-recipes` finds it
in meta-localcustom) and its dependency graph resolves (`bitbake -n plc-app` →
3 368 tasks, all resolved). Its `do_install` was validated offline: the ABI
guard passes, the 44 MB tree installs to `site-packages`, the `.so` files are
confirmed `ELF 64-bit aarch64`, and no `__pycache__` survives. What is blocked
is the packaging step of the whole build tree, not this recipe specifically.

---

## [2026-08-05] E6-E8 — found integrating the trained models into `fullpro/rpi-plc-hmi`

### E6 — MPC config was never converted when the plant input changed to voltage
**Severity: high.** The 2026-08-04 rework changed the manipulated variable from
`setpoint_rpm` to `voltage_v`, but `Phase_1_PC_Training/models/*.json` still held
the 2026-07-28 numbers:
- `constraints.json`: `u_max = 660.0` — 660 VOLTS on a 24.8 V rail. `du = +/-50`
  volts per tick. `I_max = 0.25 A` (old rig, ~10x reachable current).
  `T_max = 70` for a state that no longer exists.
- `cost_weights.json`: `R = 0.5`, tuned for a Δu measured in RPM. In volts the
  same physical move is a ~39x smaller number, so the move-suppression term was
  effectively **1542x weaker** than tuned (39.2742²).
- `safety_envelope.json`: `max_setpoint_rpm = 660`, below the rig's real ~982 RPM
  plateau, so every recommendation at full command was clipped.

**Fix**: all four rewritten in the correct units — `u_max = 24.8 V`,
`du = ±1.273 V/tick` (= the old 50 RPM/tick ÷ 39.2742), `I_max = 0.10 A` (above
the observed p99 of 0.0544 A, below the 0.15 A hard limit), `R = 771.2`
(= 0.5 × 39.2742²), `max_setpoint_rpm = 1000`. `rho_T` removed and made optional
in `mpc_controller.py`.

### E7 — the advisory published volts as RPM
**Severity: high.** `inference_engine.py` did
`raw_setpoint = float(mpc_result["u_next"])` and put it straight into
`recommended_setpoint_rpm`. Once `u` became voltage this reported a voltage as a
speed: at the rig's operating point it advised "660 RPM" for a ~22 V command,
and the safety envelope then clipped a number that never meant RPM.
**Fix**: convert with `rpm_per_volt` read from the artifact's
`preprocessing/system_parameters.json` (39.2742). A missing value raises rather
than defaulting to 1.0 — defaulting would reintroduce exactly this bug silently.
After the fix the same state advises 974.0 RPM (Δ −14.6) instead of 660.

### E8 — HMI speed calibration contradicted the measured data
**Severity: high**, and it corrupted a model input. `config.py` converted D8116
with `raw = 4.087·rpm + 1402`. Against the measured steady-state table:

| D8116 | formula | measured | error |
|---|---|---|---|
| 2906 | 368 | 191 | −177 |
| 3204 | 441 | 809 | +368 |
| 3314 | 468 | 979 | **+511** |

The register drives motor **voltage** and saturates at the rail, so no linear
formula can fit it. `raw_to_speed()` is the source of `setpoint_rpm` fed to the
model, so the error flowed straight into the `tracking_error_rpm` feature.
**Fix**: `config.CMD_CALIBRATION` now carries the 13 measured anchors and
`plc_driver.speed_to_raw/raw_to_speed` interpolate, with a monotonic subset used
for the inverse (the saturated plateau is not monotonic in speed).
`SPEED_MAX` 600 → 1000 for the same reason.

### E9 — the deployed anomaly score threw away all temporal information
**Severity: high.** `inference_engine._compute_anomaly_score()` built its input
as `np.tile(feature_vec, (window_size, 1))` — it repeated the CURRENT sample 49
times and asked the model to predict the next step from 49 identical steps.

Two consequences:
1. Every bit of temporal structure was discarded — the entire reason the model
   is an LSTM. It became a static "is this operating point odd" detector.
2. The reported score was **not comparable to its own threshold**.
   `warning_threshold` is the 95th percentile of reconstruction error over REAL
   49-step windows from the validation split; a tiled window is a state the
   plant never occupies. The measured F1 of 0.817 was obtained with real
   windows and therefore did not describe deployed behaviour.

**Fix**: a real rolling window, plus a rate limiter.

### E10 — sample rate mismatch between training and the HMI
Found while fixing E9. The model is trained at 1 Hz. The HMI polls hardware at
2 Hz (`POLL_INTERVAL = 0.5`) but runs an advisory every 5 s
(`AI_EVERY_N = 10`). Building the window inside `run_advisory()` would make 49
steps span **245 s** instead of 49 s — a completely different timescale of
behaviour — while building it at the poll rate would span 24.5 s.

**Fix**: `InferenceEngine.observe(observation)` is now separate from
`run_advisory()`. `ai_service.feed()` calls it every poll cycle; the engine
admits samples at the training period (read from the artifact's
`sampling.resample_period_ms`) and drops the rest, so the window always covers
the same wall-clock span whatever the poll rate is. A caller that only uses
`run_advisory()` still works, at the advisory rate.

**Verified after E9+E10** on the integrated `fullpro` app, feeding at 2 Hz:
nominal score 0.0218, mechanical jam 109.41, warning threshold 0.5168.

---

## [2026-08-08] Three defects found while retraining on `ai_training_data6/7.csv`

### E11 — `segment_ids` scaled every gap by 1000, silently disabling gap protection

**Symptom**: the new gap-aware splitter reported `segments: 1` on a series
containing a 997 s inter-file gap and a 212 s hole.

**Cause**: `datasets/splitting.py` computed spacing as
`pd.to_datetime(...).astype("int64") / 1e9`. pandas 2 preserves the column's own
resolution, and this data arrives as `datetime64[us]`, so the int64 cast yields
**microseconds** — the hard-coded `/1e9` turned 997 s into 0.997 s. Every gap
fell under the 5 s threshold and the whole series looked contiguous.

**Why it mattered**: this silently defeated the exact protection the module was
added to provide. Windows would have spanned a 16-minute hole while every test
still passed.

**Fix**: take spacing with `.diff().dt.total_seconds()`, which is unit-aware.
Verified: 18 segments detected, matching the 17 gaps > 5 s counted directly.

### E12 — split index and evaluation series were numbered against different frames

**Symptom**: `inject_eval_faults` reported one contiguous test run
`[[14325, 16854]]` where the split defines six runs.

**Cause**: `build_lstm_dataset` resamples before splitting, adding 85
forward-filled rows, so `split_index.npz` (16 939 rows) does not align with
`timeseries_wide.csv` (16 854). The lookup found the mismatch and **fell back to
a contiguous tail**, placing fault episodes partly on training rows.

**Note**: the pre-2026-08-08 code had the same misalignment — it applied
`val_end_idx` from the resampled frame to the raw CSV, an 85-row shift — but
silently, because a contiguous split makes a small offset look plausible.

**Fix**: the builder now writes `dataset_frame.csv`, the exact frame the split
indexes, and both evaluators read it. The length-mismatch path now **raises**
instead of falling back, so this cannot degrade quietly again.

### E13 — plant ID report labelled the operating point "RPM" when it is volts

**Symptom**: `plant_id_report.md` printed `Operating point (mean setpoint) |
12.66 RPM` for a rig whose mean speed is 467 RPM.

**Cause**: the label predates the 2026-08-04 2-state migration, after which the
manipulated variable became `voltage_v`. The number was correct (12.66 V); only
the unit was wrong. Cosmetic, but it is a thesis-facing table.

**Fix**: the label is now derived from `INPUT_NAMES[0]`.
