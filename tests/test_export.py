"""Export: marts -> Parquet, with NUMERIC turned into float."""

import json
import os
from datetime import date

import pandas as pd
import pytest

from focus_vs_realidade.export import EXPORTED_MARTS, export_marts
from focus_vs_realidade.load.postgres import apply_schema
from focus_vs_realidade.transform import build_marts

DB_URL = os.getenv("FVR_TEST_DATABASE_URL")
pytestmark = [pytest.mark.integration, pytest.mark.skipif(not DB_URL, reason="FVR_TEST_DATABASE_URL not set")]


def test_export_writes_parquet_and_metadata(tmp_path):
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DB_URL) as conn:
        conn.execute("DROP SCHEMA IF EXISTS raw, staging, marts CASCADE")
        apply_schema(conn)
        conn.execute("INSERT INTO raw.sgs_series VALUES (13522, '2024-12-01', 4.83)")
        conn.execute(
            "INSERT INTO raw.focus_annual (indicator, survey_date, ref_year, calc_base, median) "
            "VALUES ('IPCA', '2024-01-31', 2024, 0, 3.80)"
        )
        build_marts(conn)

        counts = export_marts(conn, tmp_path)
        conn.rollback()

    assert counts["parquet/forecast_errors"] == 1
    for name in EXPORTED_MARTS:
        assert (tmp_path / f"{name}.parquet").exists()
    errors = pd.read_parquet(tmp_path / "forecast_errors.parquet")
    assert errors["error"].dtype == float
    assert errors["error"].iloc[0] == pytest.approx(1.03)
    assert json.loads((tmp_path / "metadata.json").read_text())["last_focus_survey"] == date(2024, 1, 31).isoformat()
