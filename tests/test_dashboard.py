"""Dashboard smoke tests with Streamlit's AppTest (headless, no browser, no database)."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py")


def write_sample_data(folder: Path) -> None:
    rows = []
    for source, bias in (("Consenso", 0.0), ("Top 5", 0.2)):
        for indicator, realized in (("IPCA", 4.83), ("Câmbio", 6.10)):
            for year in (2023, 2024):
                for months_ahead in (23, 11, 0):
                    forecast = realized - 1.0 + bias + months_ahead * 0.01
                    survey_year = year - 1 if months_ahead >= 12 else year
                    survey_month = date(survey_year, 12 - (months_ahead % 12), 1)
                    rows.append({
                        "source": source, "indicator": indicator, "ref_year": year,
                        "survey_date": survey_month, "survey_month": survey_month, "months_ahead": months_ahead,
                        "forecast": forecast, "realized": realized,
                        "error": realized - forecast, "abs_error": abs(realized - forecast),
                    })
    errors = pd.DataFrame(rows)
    errors.to_parquet(folder / "forecast_errors.parquet", index=False)

    summary = (
        errors.pivot_table(index=["source", "indicator", "ref_year"], columns="months_ahead", values="forecast")
        .reset_index()
        .rename(columns={23: "forecast_jan_prev_year", 11: "forecast_jan"})
    )
    summary["realized"] = summary["indicator"].map({"IPCA": 4.83, "Câmbio": 6.10})
    summary["error_jan"] = summary["realized"] - summary["forecast_jan"]
    summary[["source", "indicator", "ref_year", "forecast_jan_prev_year", "forecast_jan", "realized", "error_jan"]] \
        .to_parquet(folder / "year_summary.parquet", index=False)

    c = errors[errors["source"] == "Consenso"].set_index(["indicator", "ref_year", "months_ahead"])
    t = errors[errors["source"] == "Top 5"].set_index(["indicator", "ref_year", "months_ahead"])
    duel = pd.DataFrame({
        "consensus_forecast": c["forecast"], "top5_forecast": t["forecast"], "realized": c["realized"],
        "consensus_abs_error": c["abs_error"], "top5_abs_error": t["abs_error"],
    }).reset_index()
    duel["closer"] = (duel["top5_abs_error"] < duel["consensus_abs_error"]).map({True: "Top 5", False: "Consenso"})
    duel.to_parquet(folder / "consensus_vs_top5.parquet", index=False)


@pytest.fixture
def app(tmp_path, monkeypatch):
    write_sample_data(tmp_path)
    monkeypatch.setenv("FVR_DASHBOARD_DATA", str(tmp_path))
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def test_dashboard_renders_without_errors(app):
    assert not app.exception
    assert app.title[0].value == "Focus vs. Realidade"
    assert len(app.metric) >= 4


def test_dashboard_switches_indicator(app):
    app.sidebar.selectbox[0].select("Câmbio").run()

    assert not app.exception
    assert any("R$" in m.value for m in app.metric)


def test_dashboard_asks_for_a_source_when_none_selected(app):
    app.sidebar.multiselect[0].set_value([]).run()

    assert not app.exception
    assert app.warning


def test_dashboard_explains_missing_data(tmp_path, monkeypatch):
    monkeypatch.setenv("FVR_DASHBOARD_DATA", str(tmp_path))
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()

    assert at.error


def test_dashboard_uses_brazilian_number_format(app):
    values = [m.value for m in app.metric]

    assert any(v.endswith(" p.p.") and "," in v for v in values)
    assert not any("p,p," in v for v in values)


def test_dashboard_currency_comes_before_the_number(app):
    app.sidebar.selectbox[0].select("Câmbio").run()

    assert any(m.value.startswith(("R$ ", "+R$ ", "-R$ ")) for m in app.metric)
