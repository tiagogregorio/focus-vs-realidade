"""Load-layer tests.

Unit tests run everywhere. Tests marked `integration` need a real Postgres:
set FVR_TEST_DATABASE_URL (the CI workflow does this with a Postgres service container).
"""

import os
from datetime import date

import pandas as pd
import pytest

from focus_vs_realidade.load.postgres import (
    FOCUS_ANNUAL,
    FOCUS_TOP5_ANNUAL,
    SGS_SERIES,
    apply_schema,
    prepare_rows,
    upsert,
)

DB_URL = os.getenv("FVR_TEST_DATABASE_URL")
integration = pytest.mark.skipif(not DB_URL, reason="FVR_TEST_DATABASE_URL not set")


def focus_frame(median: float = 3.9) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "indicator": ["IPCA", "IPCA"],
            "indicator_detail": [None, None],
            "survey_date": [date(2024, 1, 5), date(2024, 1, 5)],
            "ref_year": pd.array([2024, 2024], dtype="Int64"),
            "calc_base": pd.array([0, 1], dtype="Int64"),
            "mean": [3.92, 3.95],
            "median": [median, 3.91],
            "std_dev": [0.21, 0.19],
            "min_value": [3.3, 3.5],
            "max_value": [4.6, 4.5],
            "n_respondents": pd.array([105, 52], dtype="Int64"),
        }
    )


def test_prepare_rows_turns_missing_text_keys_into_empty_string():
    rows = prepare_rows(focus_frame(), FOCUS_ANNUAL)

    assert len(rows) == 2
    assert rows[0][1] == ""  # indicator_detail
    assert rows[0][3] == 2024


def test_prepare_rows_drops_rows_without_key_and_converts_na_to_none():
    df = focus_frame()
    df.loc[1, "ref_year"] = pd.NA
    df.loc[0, "std_dev"] = float("nan")

    rows = prepare_rows(df, FOCUS_ANNUAL)

    assert len(rows) == 1
    assert rows[0][7] is None  # std_dev


@pytest.fixture
def conn():
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DB_URL) as connection:
        connection.execute("DROP SCHEMA IF EXISTS raw, staging, marts CASCADE")
        apply_schema(connection)
        yield connection
        connection.rollback()


@integration
@pytest.mark.integration
def test_upsert_is_idempotent_and_updates_values(conn):
    assert upsert(conn, focus_frame(median=3.9), FOCUS_ANNUAL) == 2
    assert upsert(conn, focus_frame(median=4.1), FOCUS_ANNUAL) == 2

    count, median = conn.execute(
        "SELECT count(*), max(median) FILTER (WHERE calc_base = 0) FROM raw.focus_annual"
    ).fetchone()
    assert count == 2
    assert float(median) == pytest.approx(4.1)


@integration
@pytest.mark.integration
def test_upsert_sgs_series(conn):
    df = pd.DataFrame(
        {"series_code": [433, 433], "ref_date": [date(2024, 11, 1), date(2024, 12, 1)], "value": [0.39, 0.52]}
    )

    upsert(conn, df, SGS_SERIES)
    upsert(conn, df, SGS_SERIES)

    assert conn.execute("SELECT count(*) FROM raw.sgs_series").fetchone()[0] == 2


@integration
@pytest.mark.integration
def test_upsert_top5_without_calc_type(conn):
    df = focus_frame().drop(columns=["calc_base", "n_respondents"]).iloc[:1]

    assert upsert(conn, df, FOCUS_TOP5_ANNUAL) == 1
    assert conn.execute("SELECT calc_type FROM raw.focus_top5_annual").fetchone()[0] == ""


@integration
@pytest.mark.integration
def test_apply_schema_is_idempotent(conn):
    apply_schema(conn)
    apply_schema(conn)
