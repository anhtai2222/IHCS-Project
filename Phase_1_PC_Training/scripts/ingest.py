"""CLI: ingest raw PLC CSV into historian, derive signals, export wide CSV."""

import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="IHCS data ingestion")
    parser.add_argument("csv_path", help="Raw PLC CSV file")
    parser.add_argument("--db", default="Phase_1_PC_Training/data/historian/ihcs.sqlite")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--mapping", default="Phase_1_PC_Training/configs/plc_tag_mapping.yaml")
    parser.add_argument("--derive-config", default="Phase_1_PC_Training/configs/project.yaml")
    parser.add_argument("--csv-out", default="Phase_1_PC_Training/data/processed/timeseries_wide.csv")
    parser.add_argument("--skip-derive", action="store_true")
    parser.add_argument("--skip-export", action="store_true")
    args = parser.parse_args()

    import uuid
    run_id = args.run_id or str(uuid.uuid4())

    from Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv import ingest_csv
    print(f"Ingesting {args.csv_path} → {args.db} (run_id={run_id})")
    result = ingest_csv(
        csv_path=args.csv_path,
        db_path=args.db,
        run_id=run_id,
        mapping_path=args.mapping,
    )
    print(f"Ingested: {result}")

    if not args.skip_derive:
        from Phase_1_PC_Training.preprocessing.derive_signals import derive_signals
        print("Deriving signals...")
        result = derive_signals(db_path=args.db, config_path=args.derive_config, run_id=run_id)
        print(f"Derived: {result}")

    if not args.skip_export:
        from Phase_1_PC_Training.preprocessing.export_timeseries_csv import export_timeseries_csv
        print(f"Exporting wide CSV → {args.csv_out}")
        export_timeseries_csv(db_path=args.db, output_path=args.csv_out)
        print("Export complete")


if __name__ == "__main__":
    main()
