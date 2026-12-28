"""End-to-end run: extract from the BCB APIs, load into Postgres, build the marts.

Usage:
    python -m focus_vs_realidade.pipeline                    # everything, since 2005-01-01
    python -m focus_vs_realidade.pipeline --start 2015-01-01
    python -m focus_vs_realidade.pipeline --transform-only   # rebuild marts from data already loaded
    python -m focus_vs_realidade.pipeline --export           # also write dashboard/data/*.parquet
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import date

import psycopg
import requests

from focus_vs_realidade.config import database_dsn
from focus_vs_realidade.export import export_marts
from focus_vs_realidade.extract.focus import fetch_annual, fetch_top5_annual
from focus_vs_realidade.extract.sgs import SERIES, fetch_series
from focus_vs_realidade.http import build_session
from focus_vs_realidade.load.postgres import (
    FOCUS_ANNUAL,
    FOCUS_TOP5_ANNUAL,
    SGS_SERIES,
    apply_schema,
    upsert,
)
from focus_vs_realidade.transform import build_marts

log = logging.getLogger("focus_vs_realidade")


def extract_and_load(
    conn: psycopg.Connection,
    start: date,
    end: date | None = None,
    session: requests.Session | None = None,
) -> dict[str, int]:
    """Extract every source and upsert it into the raw layer. Returns rows written per table."""
    end = end or date.today()
    session = session or build_session()
    written = {SGS_SERIES.qualified: 0}

    apply_schema(conn)
    for name, code in SERIES.items():
        df = fetch_series(code, start, end, session=session)
        log.info("SGS %s (%d): %d rows extracted", name, code, len(df))
        written[SGS_SERIES.qualified] += upsert(conn, df, SGS_SERIES)

    focus = fetch_annual(start=start, session=session)
    log.info("Focus annual: %d rows extracted", len(focus))
    written[FOCUS_ANNUAL.qualified] = upsert(conn, focus, FOCUS_ANNUAL)

    top5 = fetch_top5_annual(start=start, session=session)
    log.info("Focus Top 5 annual: %d rows extracted", len(top5))
    written[FOCUS_TOP5_ANNUAL.qualified] = upsert(conn, top5, FOCUS_TOP5_ANNUAL)
    return written


def run(
    dsn: str,
    start: date,
    end: date | None = None,
    session: requests.Session | None = None,
    transform_only: bool = False,
    export: bool = False,
) -> dict[str, int]:
    """Full pipeline in a single transaction: nothing is committed if any step fails."""
    with psycopg.connect(dsn) as conn:
        counts = {} if transform_only else extract_and_load(conn, start, end, session)
        counts.update(build_marts(conn))
        if export:
            counts.update(export_marts(conn))
        conn.commit()
    return counts


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load BCB data (SGS + Focus) into Postgres and build the marts.")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2005, 1, 1), help="YYYY-MM-DD (default 2005-01-01)")
    parser.add_argument("--transform-only", action="store_true", help="skip extraction, only rebuild the marts")
    parser.add_argument("--export", action="store_true", help="write the marts to dashboard/data as Parquet")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    began = time.perf_counter()
    counts = run(database_dsn(), args.start, transform_only=args.transform_only, export=args.export)
    for table, rows in counts.items():
        log.info("%-26s %8d rows", table, rows)
    log.info("done in %.1fs", time.perf_counter() - began)


if __name__ == "__main__":
    main()
