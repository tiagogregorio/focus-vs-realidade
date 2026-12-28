"""Transform layer: SQL views (staging) and tables (marts) built on top of the raw layer."""

from __future__ import annotations

import logging

import psycopg

from focus_vs_realidade.load.postgres import SQL_ROOT, run_sql_files

log = logging.getLogger(__name__)

TRANSFORM_DIR = SQL_ROOT / "transform"
MART_TABLES = ("forecast_errors", "error_by_horizon", "year_summary", "consensus_vs_top5")


def build_marts(conn: psycopg.Connection) -> dict[str, int]:
    """(Re)build staging views and mart tables. Returns row counts per mart."""
    run_sql_files(conn, TRANSFORM_DIR)
    counts = {}
    for table in MART_TABLES:
        counts[f"marts.{table}"] = conn.execute(f"SELECT count(*) FROM marts.{table}").fetchone()[0]
    return counts
