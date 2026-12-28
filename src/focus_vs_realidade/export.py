"""Export the marts to Parquet so the dashboard runs without a database (e.g. on Streamlit Cloud)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pandas as pd
import psycopg

log = logging.getLogger(__name__)

DASHBOARD_DATA_DIR = Path(__file__).resolve().parents[2] / "dashboard" / "data"
EXPORTED_MARTS = ("forecast_errors", "year_summary", "consensus_vs_top5")


def read_table(conn: psycopg.Connection, table: str) -> pd.DataFrame:
    """Read a whole table, turning Postgres NUMERIC (Decimal) into float."""
    with conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {table}")
        df = pd.DataFrame(cur.fetchall(), columns=[col.name for col in cur.description])
    for col in df.columns:
        if df[col].map(lambda v: isinstance(v, Decimal)).any():
            df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    return df


def export_marts(conn: psycopg.Connection, out_dir: Path = DASHBOARD_DATA_DIR) -> dict[str, int]:
    """Write each mart to `out_dir/<name>.parquet` plus a metadata.json with the refresh time."""
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name in EXPORTED_MARTS:
        df = read_table(conn, f"marts.{name}")
        df.to_parquet(out_dir / f"{name}.parquet", index=False)
        counts[f"parquet/{name}"] = len(df)
    last_survey = conn.execute("SELECT max(survey_date) FROM raw.focus_annual").fetchone()[0]
    metadata = {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "last_focus_survey": last_survey.isoformat() if last_survey else None,
    }
    (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    log.info("exported %s to %s", ", ".join(EXPORTED_MARTS), out_dir)
    return counts
