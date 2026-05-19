"""Export wide time-series from SQLite historian to CSV."""

import argparse
import sqlite3
from pathlib import Path

import pandas as pd


def export_timeseries_csv(
    db_path: str,
    output_path: str,
    run_id: str | None = None,
    min_quality: int = 1,
) -> pd.DataFrame:
    """
    Export a wide-format time-series CSV from the historian.

    Pivots timeseries_samples by canonical signal name.
    Each row is a unique timestamp; each column is a canonical signal.

    Returns the DataFrame for downstream use.
    """
    with sqlite3.connect(db_path) as conn:
        query = """
            SELECT t.timestamp_utc, s.canonical_name, t.value, t.quality
            FROM timeseries_samples t
            JOIN signals s ON s.signal_id = t.signal_id
            WHERE t.quality >= :min_quality
        """
        params: dict = {"min_quality": min_quality}
        if run_id:
            query += " AND t.run_id = :run_id"
            params["run_id"] = run_id

        query += " ORDER BY t.timestamp_utc"
        df_long = pd.read_sql_query(query, conn, params=params)

    if df_long.empty:
        raise ValueError(
            f"No data found in historian"
            + (f" for run_id={run_id!r}" if run_id else "")
            + f" with quality>={min_quality}"
        )

    # Pivot: each canonical_name becomes a column
    # Use last value when duplicates exist at the same timestamp
    df_wide = (
        df_long[["timestamp_utc", "canonical_name", "value"]]
        .drop_duplicates(subset=["timestamp_utc", "canonical_name"], keep="last")
        .pivot(index="timestamp_utc", columns="canonical_name", values="value")
        .reset_index()
    )
    df_wide.columns.name = None
    df_wide = df_wide.sort_values("timestamp_utc").reset_index(drop=True)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    df_wide.to_csv(output_path, index=False)
    print(f"Exported {len(df_wide)} rows × {len(df_wide.columns)} cols → {output_path}")
    return df_wide


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export wide time-series CSV from IHCS historian"
    )
    parser.add_argument("--db", required=True)
    parser.add_argument("--output",
                        default="Phase_1_PC_Training/data/processed/timeseries_wide.csv")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--min-quality", type=int, default=1)
    args = parser.parse_args()

    export_timeseries_csv(
        db_path=args.db,
        output_path=args.output,
        run_id=args.run_id,
        min_quality=args.min_quality,
    )


if __name__ == "__main__":
    main()
