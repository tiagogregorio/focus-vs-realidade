"""SQL transform tests: small hand-made raw data with known answers, checked against the marts."""

import os
from datetime import date

import pandas as pd
import pytest

from focus_vs_realidade.load.postgres import FOCUS_ANNUAL, FOCUS_TOP5_ANNUAL, SGS_SERIES, apply_schema, upsert
from focus_vs_realidade.transform import build_marts

DB_URL = os.getenv("FVR_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DB_URL, reason="FVR_TEST_DATABASE_URL not set"),
]


def sgs(code, rows):
    return pd.DataFrame({"series_code": code, "ref_date": [r[0] for r in rows], "value": [r[1] for r in rows]})


def focus(rows, extra):
    df = pd.DataFrame(rows, columns=["indicator", "survey_date", "ref_year", "median"])
    df["indicator_detail"] = None
    for col, value in extra.items():
        df[col] = value
    return df


@pytest.fixture
def conn():
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DB_URL) as connection:
        connection.execute("DROP SCHEMA IF EXISTS raw, staging, marts CASCADE")
        apply_schema(connection)

        this_year = date.today().year
        upsert(connection, sgs(13522, [(date(2024, 11, 1), 4.87), (date(2024, 12, 1), 4.83)]), SGS_SERIES)
        upsert(connection, sgs(432, [(date(2024, 6, 3), 10.50), (date(2024, 12, 31), 12.25),
                                     (date(this_year, 12, 1), 99.0)]), SGS_SERIES)
        upsert(connection, sgs(1, [(date(2020, 12, 30), 5.20), (date(2020, 12, 31), 5.19),
                                   (date(2024, 12, 2), 6.00), (date(2024, 12, 30), 6.20)]), SGS_SERIES)

        upsert(connection, focus(
            [
                ("IPCA", date(2023, 1, 13), 2024, 3.50),   # Jan of the previous year: 23 months ahead
                ("IPCA", date(2024, 1, 2), 2024, 3.90),
                ("IPCA", date(2024, 1, 31), 2024, 3.80),   # last survey of Jan wins
                ("Selic", date(2024, 1, 31), 2024, 9.00),
                ("Câmbio", date(2024, 1, 31), 2024, 5.00),
                ("Câmbio", date(2020, 1, 31), 2020, 4.10),
            ],
            {"calc_base": 0, "n_respondents": 100, "mean": None, "std_dev": None, "min_value": None, "max_value": None},
        ), FOCUS_ANNUAL)
        upsert(connection, focus(
            [("IPCA", date(2024, 1, 31), 2024, 4.20), ("IPCA", date(2024, 1, 31), 2024, 3.00)],
            {"calc_type": ["L", "C"], "mean": None, "std_dev": None, "min_value": None, "max_value": None},
        ), FOCUS_TOP5_ANNUAL)

        build_marts(connection)
        yield connection
        connection.rollback()


def rows(conn, query):
    return conn.execute(query).fetchall()


def test_realized_follows_focus_definitions(conn):
    realized = dict(
        ((ind, year), float(value))
        for ind, year, value in rows(conn, "SELECT indicator, ref_year, realized FROM staging.realized_annual")
    )

    assert realized[("IPCA", 2024)] == pytest.approx(4.83)       # December 12-month IPCA
    assert realized[("Selic", 2024)] == pytest.approx(12.25)     # last observation of the year
    assert realized[("Câmbio", 2024)] == pytest.approx(6.10)     # December average (rule since 2021)
    assert realized[("Câmbio", 2020)] == pytest.approx(5.19)     # last business day (rule up to 2020)
    assert ("Selic", date.today().year) not in realized          # current year is not finished


def test_forecast_errors_use_last_survey_of_month_and_horizon(conn):
    result = rows(conn, """
        SELECT months_ahead, forecast, error FROM marts.forecast_errors
        WHERE source = 'Consenso' AND indicator = 'IPCA' AND ref_year = 2024
        ORDER BY months_ahead
    """)

    assert [(m, float(f)) for m, f, _ in result] == [(11, 3.80), (23, 3.50)]
    assert float(result[0][2]) == pytest.approx(4.83 - 3.80)


def test_top5_uses_long_term_group_and_is_compared_with_consensus(conn):
    (closer, consensus_err, top5_err), = rows(conn, """
        SELECT closer, consensus_abs_error, top5_abs_error FROM marts.consensus_vs_top5
        WHERE indicator = 'IPCA' AND ref_year = 2024 AND months_ahead = 11
    """)

    assert float(top5_err) == pytest.approx(0.63)        # 4.83 - 4.20, calc_type 'L' only
    assert float(consensus_err) == pytest.approx(1.03)
    assert closer == "Top 5"


def test_year_summary_and_horizon_metrics(conn):
    (jan_prev, jan, realized), = rows(conn, """
        SELECT forecast_jan_prev_year, forecast_jan, realized FROM marts.year_summary
        WHERE source = 'Consenso' AND indicator = 'IPCA' AND ref_year = 2024
    """)
    assert (float(jan_prev), float(jan), float(realized)) == (3.50, 3.80, 4.83)

    (n_years, mae), = rows(conn, """
        SELECT n_years, mae FROM marts.error_by_horizon
        WHERE source = 'Consenso' AND indicator = 'IPCA' AND months_ahead = 11
    """)
    assert n_years == 1
    assert float(mae) == pytest.approx(1.03)


def test_build_marts_is_repeatable(conn):
    first = build_marts(conn)
    assert build_marts(conn) == first
