"""Market expectations from the Boletim Focus (BCB Olinda OData API).

Endpoint: https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/{resource}
Resource used here: ExpectativasMercadoAnuais (forecasts for calendar-year indicators).
"""

from __future__ import annotations

from datetime import date
from urllib.parse import quote, urlencode

import pandas as pd
import requests

from focus_vs_realidade.http import build_session

FOCUS_URL = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/{resource}"
ANNUAL_RESOURCE = "ExpectativasMercadoAnuais"
PAGE_SIZE = 10_000
REQUEST_TIMEOUT = 60

# Indicator names exactly as published by the BCB.
INDICATORS = ("IPCA", "Selic", "Câmbio", "PIB Total")

# API field -> project column.
ANNUAL_COLUMNS = {
    "Indicador": "indicator",
    "IndicadorDetalhe": "indicator_detail",
    "Data": "survey_date",
    "DataReferencia": "ref_year",
    "Media": "mean",
    "Mediana": "median",
    "DesvioPadrao": "std_dev",
    "Minimo": "min",
    "Maximo": "max",
    "numeroRespondentes": "n_respondents",
    "baseCalculo": "calc_base",
}
REQUIRED_FIELDS = {"Indicador", "Data", "DataReferencia", "Mediana", "baseCalculo"}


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


def parse_annual(records: list[dict]) -> pd.DataFrame:
    """Rename and type the ExpectativasMercadoAnuais records."""
    if not records:
        return pd.DataFrame(columns=list(ANNUAL_COLUMNS.values()))
    df = pd.DataFrame(records)
    missing = REQUIRED_FIELDS - set(df.columns)
    if missing:
        raise FocusSchemaError(
            f"{ANNUAL_RESOURCE}: missing fields {sorted(missing)}; got {sorted(df.columns)}"
        )
    for field in ANNUAL_COLUMNS:
        if field not in df.columns:
            df[field] = pd.NA
    df = df[list(ANNUAL_COLUMNS)].rename(columns=ANNUAL_COLUMNS)

    df["survey_date"] = pd.to_datetime(df["survey_date"], format="%Y-%m-%d").dt.date
    df["ref_year"] = pd.to_numeric(df["ref_year"], errors="coerce").astype("Int64")
    for col in ("mean", "median", "std_dev", "min", "max"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ("n_respondents", "calc_base"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    return df


def fetch_annual(
    indicators: tuple[str, ...] | list[str] = INDICATORS,
    start: date = date(2015, 1, 1),
    session: requests.Session | None = None,
    page_size: int = PAGE_SIZE,
) -> pd.DataFrame:
    """Download annual expectations for `indicators` since `start`, following $skip pagination."""
    session = session or build_session()
    url = FOCUS_URL.format(resource=ANNUAL_RESOURCE)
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
            break
        skip += page_size
    return parse_annual(records)
