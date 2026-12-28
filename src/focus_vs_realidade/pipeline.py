"""End-to-end run: extract from the BCB APIs and load into Postgres.

Usage:
    python -m focus_vs_realidade.pipeline                  # since 2015-01-01
    python -m focus_vs_realidade.pipeline --start 2020-01-01
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import date

import psycopg
import requests

from focus_vs_realidade.config import database_dsn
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

log = logging.getLogger("focus_vs_realidade")


def run(dsn: str, start: date, end: date | None = None, session: requests.Session | None = None) -> dict[str, int]:
    """Extract every source and upsert it. Returns rows written per table."""
    end = end or date.today()
    session = session or build_session()
    written = {SGS_SERIES.qualified: 0}

    with psycopg.connect(dsn) as conn:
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

        conn.commit()
    return written


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load BCB data (SGS + Focus) into Postgres.")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2015, 1, 1), help="YYYY-MM-DD")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    began = time.perf_counter()
    written = run(database_dsn(), args.start)
    for table, rows in written.items():
        log.info("%-24s %8d rows", table, rows)
    log.info("done in %.1fs", time.perf_counter() - began)


if __name__ == "__main__":
    main()
