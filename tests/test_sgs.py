from datetime import date

import pandas as pd
import pytest

from conftest import FakeResponse, FakeSession
from focus_vs_realidade.extract.sgs import SGS_URL, date_windows, fetch_series, parse_sgs


def test_parse_sgs_types_and_columns(fixture_loader):
    df = parse_sgs(fixture_loader("sgs_433_sample.json"), code=433)

    assert list(df.columns) == ["series_code", "ref_date", "value"]
    assert df["ref_date"].iloc[0] == date(2024, 10, 1)
    assert df["value"].tolist() == [0.56, 0.39, 0.52]
    assert (df["series_code"] == 433).all()


def test_parse_sgs_rejects_unexpected_payload():
    with pytest.raises(ValueError, match="missing fields"):
        parse_sgs([{"date": "01/01/2024", "value": "1"}], code=433)


def test_date_windows_respect_ten_year_limit():
    windows = list(date_windows(date(2000, 3, 15), date(2024, 6, 30)))

    assert windows == [
        (date(2000, 3, 15), date(2009, 12, 31)),
        (date(2010, 1, 1), date(2019, 12, 31)),
        (date(2020, 1, 1), date(2024, 6, 30)),
    ]


def test_date_windows_rejects_inverted_range():
    with pytest.raises(ValueError):
        list(date_windows(date(2024, 1, 1), date(2023, 1, 1)))


def test_fetch_series_splits_requests_and_formats_dates(fixture_loader):
    session = FakeSession([FakeResponse([]), FakeResponse(fixture_loader("sgs_433_sample.json"))])

    df = fetch_series(433, date(2010, 1, 1), date(2024, 12, 31), session=session)

    assert len(session.calls) == 2
    assert session.calls[0]["url"] == SGS_URL.format(code=433)
    assert session.calls[0]["params"]["dataInicial"] == "01/01/2010"
    assert session.calls[0]["params"]["dataFinal"] == "31/12/2019"
    assert session.calls[1]["params"]["dataInicial"] == "01/01/2020"
    assert len(df) == 3


def test_fetch_series_skips_empty_windows_and_deduplicates(fixture_loader):
    sample = fixture_loader("sgs_433_sample.json")
    session = FakeSession([FakeResponse(status_code=404), FakeResponse(sample + sample[-1:])])

    df = fetch_series(433, date(2010, 1, 1), date(2024, 12, 31), session=session)

    assert len(df) == 3
    assert df["ref_date"].is_monotonic_increasing


def test_fetch_series_raises_on_server_error():
    session = FakeSession([FakeResponse(status_code=500)])

    with pytest.raises(RuntimeError):
        fetch_series(433, date(2024, 1, 1), date(2024, 12, 31), session=session)


def test_fetch_series_returns_empty_frame_when_no_data():
    session = FakeSession([FakeResponse(status_code=404)])

    df = fetch_series(433, date(2024, 1, 1), date(2024, 12, 31), session=session)

    assert isinstance(df, pd.DataFrame)
    assert df.empty
