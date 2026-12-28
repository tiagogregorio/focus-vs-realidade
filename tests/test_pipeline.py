"""End-to-end: fake BCB responses -> extract -> load into a real Postgres."""

import os
from datetime import date

import pytest

from conftest import FakeResponse, FakeSession
from focus_vs_realidade.extract.sgs import SERIES
from focus_vs_realidade.pipeline import run

DB_URL = os.getenv("FVR_TEST_DATABASE_URL")


@pytest.mark.integration
@pytest.mark.skipif(not DB_URL, reason="FVR_TEST_DATABASE_URL not set")
def test_pipeline_run_loads_every_table(fixture_loader):
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DB_URL) as conn:
        conn.execute("DROP SCHEMA IF EXISTS raw, staging, marts CASCADE")
        conn.commit()

    sgs = fixture_loader("sgs_433_sample.json")
    focus = fixture_loader("focus_annual_sample.json")
    top5 = {"value": [{**record, "tipoCalculo": "C"} for record in focus["value"][:1]]}
    session = FakeSession(
        [FakeResponse(sgs) for _ in SERIES] + [FakeResponse(focus), FakeResponse(top5)]
    )

    written = run(DB_URL, start=date(2024, 1, 1), end=date(2024, 12, 31), session=session)

    assert written["raw.sgs_series"] == 3 * len(SERIES)
    assert written["raw.focus_annual"] == 3
    assert written["raw.focus_top5_annual"] == 1
    assert "marts.forecast_errors" in written
    with psycopg.connect(DB_URL) as conn:
        series = conn.execute("SELECT count(DISTINCT series_code) FROM raw.sgs_series").fetchone()[0]
    assert series == len(SERIES)
