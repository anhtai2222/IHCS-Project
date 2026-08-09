"""
End-to-end IHCS Phase 1 training pipeline.

Steps (as of 2026-08-04):
  0a. profile     — profile the raw acquisition CSV → feature/range report
  0b. ingest_bench— REAL 5-column acquisition CSV → historian long format
  1. ingest       — long-format PLC CSV → SQLite historian
  2. derive       — compute derived signals in historian
  3. export_csv   — historian → wide time-series CSV
  4. dataset      — wide CSV → sliding-window .npz datasets + scaler
  5. lstm_anomaly — train LSTM anomaly model → ONNX + thresholds
  6. identify     — system identification: fit plant_model_ss.npz
  7a. inject_eval_faults — overlay synthetic faults on the REAL test split
  7b. evaluate    — score the exported ONNX against those labels
  8. package      — build Raspberry Pi artifact bundle (LSTM anomaly + MPC config)

[2026-08-04] Step 0b was `synthesize` — it GENERATED the training series,
because the acquisition file available at the time had no temporal structure
(|autocorr| <= 0.0176 at every lag on every channel). `ai_training_data4.csv`
does have real dynamics (speed acf(1) = 0.9986), so generation was removed and
the step now ingests the measured file. The generator is archived at
`archive/synthesis_legacy/`. See DECISION_LOG.md [2026-08-04].

Removed steps (archived to ``archive/ppo_legacy/``):
  * lstm_dynamics — no longer needed; PPO was its only consumer.
  * ppo           — replaced by Linear MPC + osqp at runtime.

See ``docs/workflow/DECISION_LOG.md`` entry [2026-05-17] for the rationale.

Each step returns a summary dict; failures are collected, not silently swallowed.
"""

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _step(name: str, fn, *args, **kwargs) -> dict:
    print(f"\n[{name}] starting...")
    try:
        result = fn(*args, **kwargs)
        print(f"[{name}] done: {json.dumps(result, default=str)[:200]}")
        return {"step": name, "status": "ok", "result": result}
    except Exception as e:
        print(f"[{name}] FAILED: {e}")
        return {"step": name, "status": "failed", "error": str(e)}


def run_pipeline(
    csv_path: str | None,
    db_path: str,
    run_id: str | None,
    mapping_config: str,
    derive_config: str,
    dataset_config: str,
    lstm_anomaly_config: str,
    export_config: str,
    root_dir: str = ".",
    raw_wide_csv: str | None = None,
    raw_source_mapping: str | None = None,
    labels_csv: str = "Phase_1_PC_Training/data/processed/anomaly_labels.csv",
    skip_profile: bool = True,
    skip_ingest_bench: bool = True,
    skip_evaluate: bool = False,
    skip_ingest: bool = False,
    skip_derive: bool = False,
    skip_export_csv: bool = False,
    skip_dataset: bool = False,
    skip_lstm_anomaly: bool = False,
    skip_identify: bool = False,
    skip_package: bool = False,
    sim_params_yaml: str | None = None,
) -> dict:
    """
    Run the full active pipeline. Returns a summary with per-step status.
    A failing step does not abort subsequent steps unless they depend on
    its output.
    """
    run_id = run_id or str(uuid.uuid4())
    started_at = datetime.now(timezone.utc).isoformat()
    results = []
    mapping_cfg = raw_source_mapping or "Phase_1_PC_Training/configs/raw_source_mapping.yaml"

    import yaml
    raw_sources = _resolve_raw_sources(raw_wide_csv, mapping_cfg)

    if not skip_profile:
        if not raw_sources:
            print("[profile] SKIPPED — no --raw-wide-csv provided")
        else:
            from Phase_1_PC_Training.preprocessing.profile_raw_source import profile_raw_csv
            full_cfg = yaml.safe_load(Path(mapping_cfg).read_text()) or {}
            src_cfg = full_cfg.get("source", {})
            # A headerless acquisition file takes its column identity from the
            # mapping's `raw_column_mapping`, not from the file. A headered one
            # names its own columns, so the profiler needs nothing extra.
            headerless = None
            if src_cfg.get("format") == "wide_headerless":
                cols = full_cfg["raw_column_mapping"]
                headerless = [
                    (cols[i].get("canonical_name") or f"col_{i}")
                    for i in sorted(cols)
                ]
            for src in raw_sources:
                stem = Path(src).stem
                results.append(_step(
                    f"profile[{stem}]", profile_raw_csv,
                    csv_path=src,
                    mapping_path=None,      # canonical mapping is index-keyed here
                    headerless_columns=headerless,
                    output_json=f"Phase_1_PC_Training/reports/raw_feature_profile_{stem}.json",
                    output_md=f"Phase_1_PC_Training/reports/raw_feature_profile_{stem}.md",
                ))

    # Each acquisition file becomes its own historian run. They are never
    # concatenated — see ingest_bench_sources for why.
    bench_segments: list[dict] = []
    if not skip_ingest_bench:
        if not raw_sources:
            print("[ingest_bench] SKIPPED — no --raw-wide-csv provided")
        else:
            from Phase_1_PC_Training.preprocessing.ingest_bench_csv import (
                ingest_bench_sources,
            )
            bench = _step(
                "ingest_bench", ingest_bench_sources,
                csv_paths=raw_sources,
                mapping_path=mapping_cfg,
            )
            results.append(bench)
            if bench["status"] == "ok":
                bench_segments = bench["result"]["segments"]
                skip_ingest = False

    if not skip_ingest:
        from Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv import ingest_csv
        # Either the segments produced above, or a single long CSV passed in.
        to_ingest = (
            [(f"{run_id}_{s['segment_id']}", s["outputs"]["long_csv"])
             for s in bench_segments]
            if bench_segments
            else ([(run_id, csv_path)] if csv_path else [])
        )
        if not to_ingest:
            print("[ingest] SKIPPED — no csv_path provided")
        for seg_run_id, seg_csv in to_ingest:
            results.append(_step(
                f"ingest[{seg_run_id}]", ingest_csv,
                csv_path=seg_csv,
                db_path=db_path,
                run_id=seg_run_id,
                mapping_path=mapping_config,
            ))

    if not skip_derive:
        from Phase_1_PC_Training.preprocessing.derive_signals import derive_signals
        # run_id=None derives every run in the historian, each independently.
        # That per-run reset is what keeps the trailing current filter and the
        # first-difference signals from bleeding across an acquisition boundary.
        results.append(_step(
            "derive", derive_signals,
            db_path=db_path,
            config_path=derive_config,
            run_id=None if (bench_segments or skip_ingest) else run_id,
        ))

    if not skip_export_csv:
        from Phase_1_PC_Training.preprocessing.export_timeseries_csv import export_timeseries_csv
        ds_cfg = yaml.safe_load(Path(dataset_config).read_text())
        csv_out = ds_cfg.get("paths", {}).get("timeseries_csv", "Phase_1_PC_Training/data/processed/timeseries_wide.csv")
        export = _step(
            "export_csv", export_timeseries_csv,
            db_path=db_path,
            output_path=csv_out,
        )
        results.append(export)
        # Everything below reads that CSV. If the export failed, a stale copy
        # from a previous acquisition is still sitting on disk, and continuing
        # would train and package a model on the WRONG dataset while reporting
        # success on every step. Stop instead.
        if export["status"] == "failed":
            skip_dataset = skip_lstm_anomaly = skip_identify = True
            skip_evaluate = skip_package = True
            print("[export_csv] failed — skipping dataset/train/identify/"
                  "evaluate/package, which all consume its output")

    if not skip_dataset:
        from Phase_1_PC_Training.datasets.build_lstm_dataset import build_lstm_dataset
        results.append(_step("dataset", build_lstm_dataset, dataset_config))

    if not skip_lstm_anomaly:
        from Phase_1_PC_Training.training.train_lstm_anomaly import train_lstm_anomaly
        results.append(_step("lstm_anomaly", train_lstm_anomaly, lstm_anomaly_config))

    if not skip_identify:
        from Phase_1_PC_Training.identification.identify_plant import identify_plant
        import yaml
        ds_cfg = yaml.safe_load(Path(dataset_config).read_text())
        wide_csv = ds_cfg.get("paths", {}).get("timeseries_csv")
        # Fit the plant from the exported historian series when it exists, so
        # the MPC model and the LSTM describe the same process. Fall back to
        # the simulator path only if the export is missing.
        use_csv = wide_csv is not None and Path(wide_csv).exists()
        results.append(_step(
            "identify_plant", identify_plant,
            sim_params_yaml=sim_params_yaml,
            data_csv=wide_csv if use_csv else None,
            labels_csv=labels_csv if use_csv and Path(labels_csv).exists() else None,
        ))

    if not skip_evaluate:
        import yaml
        ds_cfg = yaml.safe_load(Path(dataset_config).read_text())
        out_dir = Path(ds_cfg.get("paths", {}).get("output_dir", "."))
        # The dataset builder's own frame, not the raw export: the split index
        # is numbered against it. Falls back to the export only when a dataset
        # predating 2026-08-08 is on disk.
        frame_csv = out_dir / "dataset_frame.csv"
        base_csv = (str(frame_csv) if frame_csv.exists()
                    else ds_cfg.get("paths", {}).get("timeseries_csv"))
        eval_csv = str(Path(base_csv).with_name("timeseries_wide_eval.csv"))

        # [2026-08-04] Ground truth is created HERE, at evaluation time, by
        # overlaying synthetic faults on the real held-out baseline — training
        # never sees them. This is the only remaining synthetic data in the
        # pipeline (decision Q1, DECISION_LOG [2026-08-04]).
        from Phase_1_PC_Training.evaluation.inject_eval_faults import inject_eval_faults
        injected = _step(
            "inject_eval_faults", inject_eval_faults,
            timeseries_csv=base_csv,
            dataset_config=dataset_config,
            output_csv=eval_csv,
            labels_csv=labels_csv,
        )
        results.append(injected)

        if injected["status"] == "ok" and Path(labels_csv).exists():
            from Phase_1_PC_Training.evaluation.evaluate_anomaly_detector import (
                evaluate_anomaly_detector,
            )
            results.append(_step(
                "evaluate_anomaly", evaluate_anomaly_detector,
                dataset_config=dataset_config,
                lstm_config=lstm_anomaly_config,
                labels_csv=labels_csv,
                timeseries_csv=eval_csv,
            ))

    if not skip_package:
        from Phase_1_PC_Training.export.package_for_raspi import package_for_raspi
        results.append(_step("package", package_for_raspi, export_config, root_dir))

    failed = [r for r in results if r["status"] == "failed"]
    summary = {
        "run_id": run_id,
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "steps": results,
        "failed_count": len(failed),
        "failed_steps": [r["step"] for r in failed],
    }
    return summary


def _resolve_raw_sources(raw_wide_csv, mapping_cfg: str) -> list[str]:
    """Acquisition files to process, from the CLI or the mapping's own list.

    ``raw_source_mapping.yaml: source.files`` is the default so a re-run needs
    no arguments and cannot silently pick up a different set of files than the
    calibration was measured from.
    """
    import yaml

    if raw_wide_csv:
        return [raw_wide_csv] if isinstance(raw_wide_csv, str) else list(raw_wide_csv)
    src = (yaml.safe_load(Path(mapping_cfg).read_text()) or {}).get("source", {}) or {}
    listed = src.get("files") or ([src["file"]] if src.get("file") else [])
    return [f for f in listed if Path(f).exists()]


def _default(key: str, root: str) -> str:
    defaults = {
        "db": "Phase_1_PC_Training/data/historian/ihcs.sqlite",
        "mapping": "Phase_1_PC_Training/configs/plc_tag_mapping.yaml",
        "derive": "Phase_1_PC_Training/configs/project.yaml",
        "dataset": "Phase_1_PC_Training/configs/dataset.yaml",
        "lstm_ano": "Phase_1_PC_Training/configs/lstm_anomaly.yaml",
        "export": "Phase_1_PC_Training/configs/export_raspi.yaml",
    }
    return str(Path(root) / defaults[key])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run IHCS Phase 1 training pipeline")
    parser.add_argument("--csv", default=None,
                        help="Long-format PLC CSV to ingest (skip ingest if omitted)")
    parser.add_argument("--db", default=None)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--root", default=".")
    parser.add_argument("--raw-wide-csv", nargs="*", default=None,
                        help="Wide acquisition CSV(s) to profile and ingest, one "
                             "historian run each (enables the profile step). "
                             "Omit to use raw_source_mapping.yaml: source.files")
    parser.add_argument("--raw-source-mapping",
                        default="Phase_1_PC_Training/configs/raw_source_mapping.yaml")
    parser.add_argument("--labels-csv",
                        default="Phase_1_PC_Training/data/processed/anomaly_labels.csv")
    parser.add_argument("--profile", action="store_true",
                        help="Run the raw-source profiling step")
    parser.add_argument("--skip-ingest-bench", action="store_true",
                        help="Do not ingest the raw acquisition files. By default "
                             "they ARE ingested, from --raw-wide-csv or from "
                             "raw_source_mapping.yaml: source.files")
    parser.add_argument("--skip-evaluate", action="store_true")
    parser.add_argument("--skip-ingest", action="store_true")
    parser.add_argument("--skip-derive", action="store_true")
    parser.add_argument("--skip-export-csv", action="store_true")
    parser.add_argument("--skip-dataset", action="store_true")
    parser.add_argument("--skip-lstm-anomaly", action="store_true")
    parser.add_argument("--skip-identify", action="store_true")
    parser.add_argument("--skip-package", action="store_true")
    parser.add_argument("--sim-params-yaml", default=None,
                        help="Optional system_parameters.yaml for plant identification.")
    args = parser.parse_args()

    root = args.root
    summary = run_pipeline(
        csv_path=args.csv,
        db_path=args.db or _default("db", root),
        run_id=args.run_id,
        mapping_config=_default("mapping", root),
        derive_config=_default("derive", root),
        dataset_config=_default("dataset", root),
        lstm_anomaly_config=_default("lstm_ano", root),
        export_config=_default("export", root),
        root_dir=root,
        raw_wide_csv=args.raw_wide_csv,
        raw_source_mapping=args.raw_source_mapping,
        labels_csv=args.labels_csv,
        skip_profile=not (args.profile or args.raw_wide_csv is not None),
        skip_ingest_bench=args.skip_ingest_bench,
        # ingest is driven by the bench segments when they exist, so it must not
        # be skipped just because no single --csv was given.
        skip_evaluate=args.skip_evaluate,
        skip_ingest=args.skip_ingest,
        skip_derive=args.skip_derive,
        skip_export_csv=args.skip_export_csv,
        skip_dataset=args.skip_dataset,
        skip_lstm_anomaly=args.skip_lstm_anomaly,
        skip_identify=args.skip_identify,
        skip_package=args.skip_package,
        sim_params_yaml=args.sim_params_yaml,
    )
    print("\n" + "=" * 60)
    print(f"Pipeline complete. Failed steps: {summary['failed_count']}")
    for r in summary["steps"]:
        status = "OK" if r["status"] == "ok" else "FAILED"
        print(f"  [{status}] {r['step']}")
    if summary["failed_count"]:
        sys.exit(1)
