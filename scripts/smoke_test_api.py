"""Quick live check against the real BCB APIs (run from your machine, needs internet).

Usage:
    python scripts/smoke_test_api.py
"""

from __future__ import annotations

from datetime import date, timedelta

from focus_vs_realidade.extract.focus import fetch_annual, fetch_top5_annual
from focus_vs_realidade.extract.sgs import SERIES, fetch_series


def main() -> None:
    today = date.today()

    print("== SGS (realized indicators) ==")
    for name in ("ipca_mensal", "selic_meta"):
        df = fetch_series(SERIES[name], today - timedelta(days=400), today)
        print(f"{name} (code {SERIES[name]}): {len(df)} rows, last = {df.tail(1).to_dict('records')}")

    print("\n== Focus (annual expectations) ==")
    df = fetch_annual(["IPCA", "Selic"], start=today - timedelta(days=30))
    print(f"{len(df)} rows | columns: {list(df.columns)}")
    print(df.tail(4).to_string(index=False))

    print("\n== Focus Top 5 (annual expectations) ==")
    top5 = fetch_top5_annual(["IPCA", "Selic"], start=today - timedelta(days=60))
    print(f"{len(top5)} rows | columns: {list(top5.columns)}")
    print(top5.tail(4).to_string(index=False))

    print("\nOK: both APIs answered and the parsers understood the responses.")


if __name__ == "__main__":
    main()
