"""Realized indicators from the BCB SGS API (Sistema Gerenciador de Séries Temporais).

Endpoint: https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados
The BCB limits queries on daily series to 10-year windows, so long ranges are
split into windows and concatenated.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import pandas as pd
import requests

from focus_vs_realidade.http import build_session

SGS_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"
MAX_WINDOW_YEARS = 10
REQUEST_TIMEOUT = 30

# Series used by the project (code -> short name).
SERIES: dict[str, int] = {
    "ipca_mensal": 433,  # IPCA, monthly change (%)
    "ipca_12m": 13522,  # IPCA, 12-month accumulated (%)
    "selic_meta": 432,  # Selic target set by Copom (% p.a., daily)
    "cambio_ptax_venda": 1,  # USD/BRL PTAX, sell (daily)
    "pib_variacao_anual": 7326,  # GDP, real annual change (%)
}

OUTPUT_COLUMNS = ["series_code", "ref_date", "value"]


def date_windows(start: date, end: date, years: int = MAX_WINDOW_YEARS) -> Iterator[tuple[date, date]]:
    """Yield consecutive [start, end] windows covering at most `years` calendar years each."""
    if start > end:
        raise ValueError(f"start ({start}) is after end ({end})")
    current = start
    while current <= end:
        window_end = min(date(current.year + years - 1, 12, 31), end)
        yield current, window_end
        current = date(window_end.year + 1, 1, 1)


def parse_sgs(payload: list[dict], code: int) -> pd.DataFrame:
    """Turn the SGS JSON list [{"data": "dd/mm/aaaa", "valor": "0.42"}, ...] into a typed DataFrame."""
    if not payload:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    df = pd.DataFrame(payload)
    missing = {"data", "valor"} - set(df.columns)
    if missing:
        raise ValueError(f"SGS series {code}: unexpected payload, missing fields {sorted(missing)}")
    return pd.DataFrame(
        {
            "series_code": code,
            "ref_date": pd.to_datetime(df["data"], format="%d/%m/%Y").dt.date,
            "value": pd.to_numeric(df["valor"], errors="coerce"),
        }
    )[OUTPUT_COLUMNS]


def fetch_series(
    code: int,
    start: date,
    end: date,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    """Download one SGS series between `start` and `end` (inclusive)."""
    session = session or build_session()
    frames = []
    for window_start, window_end in date_windows(start, end):
        response = session.get(
            SGS_URL.format(code=code),
            params={
                "formato": "json",
                "dataInicial": window_start.strftime("%d/%m/%Y"),
                "dataFinal": window_end.strftime("%d/%m/%Y"),
            },
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code == 404:
            # SGS answers 404 when a window has no observations (e.g. before the series began).
            continue
        response.raise_for_status()
        parsed = parse_sgs(response.json(), code)
        if not parsed.empty:
            frames.append(parsed)

    if not frames:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    return (
        pd.concat(frames, ignore_index=True)
        .drop_duplicates(subset=["series_code", "ref_date"], keep="last")
        .sort_values("ref_date")
        .reset_index(drop=True)
    )
