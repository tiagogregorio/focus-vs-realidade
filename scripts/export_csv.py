"""Export sample data to CSV (Excel-friendly: ';' separator, ',' decimal) for quick exploration.

Usage:
    python scripts/export_csv.py

Files go to data/ (git-ignored).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from focus_vs_realidade.extract.focus import fetch_annual
from focus_vs_realidade.extract.sgs import SERIES, fetch_series

OUT = Path("data")
CSV_OPTIONS = {"index": False, "sep": ";", "decimal": ",", "encoding": "utf-8-sig"}


def main() -> None:
    OUT.mkdir(exist_ok=True)

    ipca_12m = fetch_series(SERIES["ipca_12m"], date(2015, 1, 1), date.today())
    ipca_12m.to_csv(OUT / "ipca_12m.csv", **CSV_OPTIONS)
    print(f"data/ipca_12m.csv          {len(ipca_12m):>5} rows (realized IPCA, 12-month)")

    focus = fetch_annual(["IPCA"], start=date(2024, 1, 1))
    focus_2024 = focus.query("ref_year == 2024 and calc_base == 0")
    focus_2024.to_csv(OUT / "focus_ipca_2024.csv", **CSV_OPTIONS)
    print(f"data/focus_ipca_2024.csv   {len(focus_2024):>5} rows (Focus forecasts for 2024 IPCA)")

    dec_2024 = ipca_12m.loc[ipca_12m["ref_date"] == date(2024, 12, 1), "value"]
    first_forecast = focus_2024.sort_values("survey_date")["median"].iloc[0]
    if not dec_2024.empty:
        realized = dec_2024.iloc[0]
        print(
            f"\nIPCA 2024: Focus median in early Jan/2024 = {first_forecast:.2f}% | "
            f"realized = {realized:.2f}% | error = {realized - first_forecast:+.2f} p.p."
        )


if __name__ == "__main__":
    main()
