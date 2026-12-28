"""Idempotent upserts into the Postgres raw layer.

Rows are bulk-copied into a temporary table and merged with INSERT ... ON CONFLICT,
so re-running the pipeline updates existing rows instead of duplicating them.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import psycopg
from psycopg import sql

log = logging.getLogger(__name__)

SQL_ROOT = Path(__file__).resolve().parents[3] / "sql"
SQL_DIR = SQL_ROOT / "raw"


@dataclass(frozen=True)
class TableSpec:
    schema: str
    name: str
    columns: tuple[str, ...]
    key: tuple[str, ...]
    text_defaults: tuple[str, ...] = ()  # nullable text keys stored as '' (NULL can't be in a primary key)

    @property
    def qualified(self) -> str:
        return f"{self.schema}.{self.name}"


SGS_SERIES = TableSpec(
    schema="raw",
    name="sgs_series",
    columns=("series_code", "ref_date", "value"),
    key=("series_code", "ref_date"),
)
FOCUS_ANNUAL = TableSpec(
    schema="raw",
    name="focus_annual",
    columns=(
        "indicator", "indicator_detail", "survey_date", "ref_year", "calc_base",
        "mean", "median", "std_dev", "min_value", "max_value", "n_respondents",
    ),
    key=("indicator", "indicator_detail", "survey_date", "ref_year", "calc_base"),
    text_defaults=("indicator_detail",),
)
FOCUS_TOP5_ANNUAL = TableSpec(
    schema="raw",
    name="focus_top5_annual",
    columns=(
        "indicator", "indicator_detail", "survey_date", "ref_year", "calc_type",
        "mean", "median", "std_dev", "min_value", "max_value",
    ),
    key=("indicator", "indicator_detail", "survey_date", "ref_year", "calc_type"),
    text_defaults=("indicator_detail", "calc_type"),
)


def run_sql_files(conn: psycopg.Connection, sql_dir: Path) -> None:
    """Run every .sql file in `sql_dir`, in name order. Files must be idempotent."""
    files = sorted(sql_dir.glob("*.sql"))
    if not files:
        raise FileNotFoundError(f"no .sql files in {sql_dir}")
    for path in files:
        conn.execute(path.read_text(encoding="utf-8"))
        log.info("applied %s/%s", sql_dir.name, path.name)


def apply_schema(conn: psycopg.Connection, sql_dir: Path = SQL_DIR) -> None:
    """Create the raw layer tables (idempotent)."""
    run_sql_files(conn, sql_dir)


def prepare_rows(df: pd.DataFrame, spec: TableSpec) -> list[tuple]:
    """Select the table columns, normalize text keys and drop rows with missing keys."""
    frame = df.reindex(columns=list(spec.columns)).astype(object)
    for col in spec.text_defaults:
        frame[col] = frame[col].where(frame[col].notna(), "")
    frame = frame.where(frame.notna(), None)

    has_keys = frame[list(spec.key)].notna().all(axis=1)
    dropped = int((~has_keys).sum())
    if dropped:
        log.warning("%s: dropped %d rows with missing key values", spec.qualified, dropped)
    return [tuple(row) for row in frame[has_keys].itertuples(index=False, name=None)]


def upsert(conn: psycopg.Connection, df: pd.DataFrame, spec: TableSpec) -> int:
    """Insert or update `df` into the table described by `spec`. Returns rows written."""
    rows = prepare_rows(df, spec)
    if not rows:
        return 0

    target = sql.Identifier(spec.schema, spec.name)
    temp = sql.Identifier(f"tmp_{spec.name}")
    cols = sql.SQL(", ").join(map(sql.Identifier, spec.columns))
    keys = sql.SQL(", ").join(map(sql.Identifier, spec.key))
    updates = sql.SQL(", ").join(
        [sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(c)) for c in spec.columns if c not in spec.key]
        + [sql.SQL("loaded_at = now()")]
    )

    with conn.cursor() as cur:
        cur.execute(
            sql.SQL("CREATE TEMP TABLE {temp} (LIKE {target} INCLUDING DEFAULTS) ON COMMIT DROP").format(
                temp=temp, target=target
            )
        )
        with cur.copy(sql.SQL("COPY {temp} ({cols}) FROM STDIN").format(temp=temp, cols=cols)) as copy:
            for row in rows:
                copy.write_row(row)
        cur.execute(
            sql.SQL(
                "INSERT INTO {target} ({cols}) SELECT {cols} FROM {temp} "
                "ON CONFLICT ({keys}) DO UPDATE SET {updates}"
            ).format(target=target, cols=cols, temp=temp, keys=keys, updates=updates)
        )
        written = cur.rowcount
        cur.execute(sql.SQL("DROP TABLE {temp}").format(temp=temp))
    log.info("%s: %d rows upserted", spec.qualified, written)
    return written
