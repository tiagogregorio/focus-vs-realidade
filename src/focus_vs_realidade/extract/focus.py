"""Market expectations from the Boletim Focus (BCB Olinda OData API).

Endpoint: https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/{resource}
Resources used here:
- ExpectativasMercadoAnuais: consensus of all respondents for calendar-year indicators.
- ExpectativasMercadoTop5Anuais: the same, restricted to the BCB "Top 5" most accurate forecasters.
"""

from __future__ import annotations

from datetime import date
from urllib.parse import quote, urlencode

import pandas as pd
import requests

from focus_vs_realidade.http import build_session

FOCUS_URL = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/{resource}"
ANNUAL_RESOURCE = "ExpectativasMercadoAnuais"
TOP5_ANNUAL_RESOURCE = "ExpectativasMercadoTop5Anuais"
PAGE_SIZE = 10_000
REQUEST_TIMEOUT = 60

# Indicator names exactly as published by the BCB.
INDICATORS = ("IPCA", "Selic", "Câmbio", "PIB Total")

STAT_COLUMNS = {
    "Media": "mean",
    "Mediana": "median",
    "DesvioPadrao": "std_dev",
    "Minimo": "min_value",
    "Maximo": "max_value",
}

# API field -> project column.
ANNUAL_COLUMNS = {
    "Indicador": "indicator",
    "IndicadorDetalhe": "indicator_detail",
    "Data": "survey_date",
    "DataReferencia": "ref_year",
    **STAT_COLUMNS,
    "numeroRespondentes": "n_respondents",
    "baseCalculo": "calc_base",
}
ANNUAL_REQUIRED = {"Indicador", "Data", "DataReferencia", "Mediana", "baseCalculo"}

TOP5_ANNUAL_COLUMNS = {
    "Indicador": "indicator",
    "IndicadorDetalhe": "indicator_detail",
    "Data": "survey_date",
    "DataReferencia": "ref_year",
    "tipoCalculo": "calc_type",
    **STAT_COLUMNS,
}
TOP5_ANNUAL_REQUIRED = {"Indicador", "Data", "DataReferencia", "Mediana"}


class FocusSchemaError(ValueError):
    """Raised when the API response no longer has the fields this pipeline relies on."""


class FocusApiError(RuntimeError):
    """Raised when the Olinda API rejects a request; carries the server's own message."""


def build_query(params: dict) -> str:
    """Encode OData params with %20 for spaces.

    requests encodes spaces as '+', which Olinda's OData parser rejects with HTTP 400.
    """
    return urlencode(params, quote_via=quote, safe="$,'()")


def build_filter(indicators: tuple[str, ...] | list[str], start: date) -> str:
    """OData $filter, e.g. "(Indicador eq 'IPCA' or Indicador eq 'Selic') and Data ge '2015-01-01'"."""
    if not indicators:
        raise ValueError("at least one indicator is required")
    names = " or ".join(f"Indicador eq '{name}'" for name in indicators)
    return f"({names}) and Data ge '{start.isoformat()}'"


def _parse(records: list[dict], columns: dict[str, str], required: set[str], resource: str) -> pd.DataFrame:
    """Rename API fields to project columns and apply types shared by every Focus resource."""
    if not records:
        return pd.DataFrame(columns=list(columns.values()))
    df = pd.DataFrame(records)
    missing = required - set(df.columns)
    if missing:
        raise FocusSchemaError(f"{resource}: missing fields {sorted(missing)}; got {sorted(df.columns)}")
    for field in columns:
        if field not in df.columns:
            df[field] = pd.NA
    df = df[list(columns)].rename(columns=columns)

    df["survey_date"] = pd.to_datetime(df["survey_date"], format="%Y-%m-%d").dt.date
    df["ref_year"] = pd.to_numeric(df["ref_year"], errors="coerce").astype("Int64")
    for col in STAT_COLUMNS.values():
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def parse_annual(records: list[dict]) -> pd.DataFrame:
    """Typed ExpectativasMercadoAnuais records."""
    df = _parse(records, ANNUAL_COLUMNS, ANNUAL_REQUIRED, ANNUAL_RESOURCE)
    for col in ("n_respondents", "calc_base"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    return df


def parse_top5_annual(records: list[dict]) -> pd.DataFrame:
    """Typed ExpectativasMercadoTop5Anuais records."""
    return _parse(records, TOP5_ANNUAL_COLUMNS, TOP5_ANNUAL_REQUIRED, TOP5_ANNUAL_RESOURCE)


def _fetch_records(
    resource: str,
    indicators: tuple[str, ...] | list[str],
    start: date,
    session: requests.Session,
    page_size: int,
) -> list[dict]:
    """Download every record of `resource` matching the filter, following $skip pagination."""
    url = FOCUS_URL.format(resource=resource)
    records: list[dict] = []
    skip = 0
    while True:
        query = build_query(
            {
                "$format": "json",
                "$filter": build_filter(indicators, start),
                "$orderby": "Data,Indicador,DataReferencia",
                "$top": page_size,
                "$skip": skip,
            }
        )
        response = session.get(f"{url}?{query}", timeout=REQUEST_TIMEOUT)
        if response.status_code >= 400:
            detail = (getattr(response, "text", "") or "").strip()[:500]
            raise FocusApiError(f"Olinda returned HTTP {response.status_code}: {detail or 'no details'}")
        page = response.json().get("value", [])
        records.extend(page)
        if len(page) < page_size:
            return records
        skip += page_size


def fetch_annual(
    indicators: tuple[str, ...] | list[str] = INDICATORS,
    start: date = date(2015, 1, 1),
    session: requests.Session | None = None,
    page_size: int = PAGE_SIZE,
) -> pd.DataFrame:
    """Consensus annual expectations (all respondents) since `start`."""
    records = _fetch_records(ANNUAL_RESOURCE, indicators, start, session or build_session(), page_size)
    return parse_annual(records)


def fetch_top5_annual(
    indicators: tuple[str, ...] | list[str] = INDICATORS,
    start: date = date(2015, 1, 1),
    session: requests.Session | None = None,
    page_size: int = PAGE_SIZE,
) -> pd.DataFrame:
    """Annual expectations of the BCB Top 5 forecasters since `start`."""
    records = _fetch_records(TOP5_ANNUAL_RESOURCE, indicators, start, session or build_session(), page_size)
    return parse_top5_annual(records)
