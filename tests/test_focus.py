from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest

from conftest import FakeResponse, FakeSession
from focus_vs_realidade.extract.focus import (
    FocusApiError,
    FocusSchemaError,
    build_filter,
    build_query,
    fetch_annual,
    parse_annual,
)


def test_build_filter_combines_indicators_and_start_date():
    result = build_filter(["IPCA", "Selic"], date(2015, 1, 1))

    assert result == "(Indicador eq 'IPCA' or Indicador eq 'Selic') and Data ge '2015-01-01'"


def test_build_filter_requires_an_indicator():
    with pytest.raises(ValueError):
        build_filter([], date(2015, 1, 1))


def test_parse_annual_renames_and_types(fixture_loader):
    df = parse_annual(fixture_loader("focus_annual_sample.json")["value"])

    assert {"indicator", "survey_date", "ref_year", "median", "calc_base"} <= set(df.columns)
    assert df["survey_date"].iloc[0] == date(2024, 1, 5)
    assert df["ref_year"].iloc[0] == 2024
    assert df["median"].iloc[0] == pytest.approx(3.9)
    assert df["calc_base"].tolist() == [0, 1, 0]


def test_parse_annual_fails_loudly_when_schema_changes():
    with pytest.raises(FocusSchemaError, match="Mediana"):
        parse_annual([{"Indicador": "IPCA", "Data": "2024-01-05", "DataReferencia": "2024", "baseCalculo": 0}])


def _query(call) -> dict:
    return {key: values[0] for key, values in parse_qs(urlsplit(call["url"]).query).items()}


def test_build_query_encodes_spaces_as_percent_20():
    query = build_query({"$filter": "Indicador eq 'IPCA'", "$top": 10})

    assert "+" not in query
    assert query == "$filter=Indicador%20eq%20'IPCA'&$top=10"


def test_fetch_annual_follows_pagination(fixture_loader):
    records = fixture_loader("focus_annual_sample.json")["value"]
    session = FakeSession([FakeResponse({"value": records[:2]}), FakeResponse({"value": records[2:]})])

    df = fetch_annual(["IPCA", "Selic"], date(2024, 1, 1), session=session, page_size=2)

    assert len(df) == 3
    assert [_query(call)["$skip"] for call in session.calls] == ["0", "2"]
    assert _query(session.calls[0])["$top"] == "2"
    assert "Indicador eq 'Selic'" in _query(session.calls[0])["$filter"]
    assert "+" not in urlsplit(session.calls[0]["url"]).query


def test_fetch_annual_surfaces_server_message_on_error():
    session = FakeSession([FakeResponse(status_code=400, text="Syntax error at position 12")])

    with pytest.raises(FocusApiError, match="400: Syntax error at position 12"):
        fetch_annual(["IPCA"], date(2024, 1, 1), session=session)


def test_parse_top5_accepts_missing_optional_fields():
    from focus_vs_realidade.extract.focus import parse_top5_annual

    df = parse_top5_annual(
        [{"Indicador": "IPCA", "Data": "2024-01-05", "DataReferencia": "2024", "Mediana": 3.85, "tipoCalculo": "C"}]
    )

    assert df["calc_type"].iloc[0] == "C"
    assert df["median"].iloc[0] == pytest.approx(3.85)
    assert "n_respondents" not in df.columns
