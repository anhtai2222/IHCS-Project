"""
End-to-end IHCS Phase 1 training pipeline.

Steps (as of 2026-05-17, post PPO → MPC pivot):
  1. ingest       — raw PLC CSV → SQLite historian
  2. derive       — compute derived signals in historian
  3. export_csv   — historian → wide time-series CSV
  4. dataset      — wide CSV → sliding-window .npz datasets + scaler
  5. lstm_anomaly — train LSTM anomaly model → ONNX + thresholds
  6. identify     — system identification: fit plant_model_ss.npz  [TODO M1]
  7. package      — build Raspberry Pi artifact bundle (LSTM anomaly + MPC config)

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

    if not skip_ingest:
        if csv_path is None:
            print("[ingest] SKIPPED — no csv_path provided")
        else:
            from Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv import ingest_csv
            results.append(_step(
                "ingest", ingest_csv,
                csv_path=csv_path,
                db_path=db_path,
                run_id=run_id,
                mapping_path=mapping_config,
            ))

    if not skip_derive:
        from Phase_1_PC_Training.preprocessing.derive_signals import derive_signals
        results.append(_step(
            "derive", derive_signals,
            db_path=db_path,
            config_path=derive_config,
            run_id=run_id if not skip_ingest else None,
        ))

    if not skip_export_csv:
        from Phase_1_PC_Training.preprocessing.export_timeseries_csv import export_timeseries_csv
        import yaml
        ds_cfg = yaml.safe_load(Path(dataset_config).read_text())
        csv_out = ds_cfg.get("paths", {}).get("timeseries_csv", "Phase_1_PC_Training/data/processed/timeseries_wide.csv")
        results.append(_step(
            "export_csv", export_timeseries_csv,
            db_path=db_path,
            output_path=csv_out,
        ))

    if not skip_dataset:
        from Phase_1_PC_Training.datasets.build_lstm_dataset import build_lstm_dataset
        results.append(_step("dataset", build_lstm_dataset, dataset_config))

    if not skip_lstm_anomaly:
        from Phase_1_PC_Training.training.train_lstm_anomaly import train_lstm_anomaly
        results.append(_step("lstm_anomaly", train_lstm_anomaly, lstm_anomaly_config))

    if not skip_identify:
        from Phase_1_PC_Training.identification.identify_plant import identify_plant
        results.append(_step(
            "identify_plant", identify_plant,
            sim_params_yaml=sim_params_yaml,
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
    parser.add_argument("--csv", default=None, help="Raw PLC CSV file (skip ingest if omitted)")
    parser.add_argument("--db", default=None)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--root", default=".")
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
        skip_ingest=args.skip_ingest or args.csv is None,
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
