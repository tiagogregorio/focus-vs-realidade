"""Print the headline results from the marts and export them to CSV (data/marts/, git-ignored).

Usage:
    python scripts/report.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import psycopg

from focus_vs_realidade.config import database_dsn
from focus_vs_realidade.transform import MART_TABLES

OUT = Path("data") / "marts"
CSV_OPTIONS = {"index": False, "sep": ";", "decimal": ",", "encoding": "utf-8-sig"}


def query(conn: psycopg.Connection, sql: str) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql)
        columns = [col.name for col in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=columns)


def section(title: str, df: pd.DataFrame) -> None:
    print(f"\n== {title} ==")
    print(df.to_string(index=False) if not df.empty else "(no data)")


def main() -> None:
    pd.set_option("display.width", 160)
    with psycopg.connect(database_dsn()) as conn:
        section(
            "Mean absolute error of the consensus, by months before year end (p.p. or R$)",
            query(conn, """
                SELECT indicator,
                       max(mae) FILTER (WHERE months_ahead = 23) AS "jan ano anterior",
                       max(mae) FILTER (WHERE months_ahead = 11) AS "jan do ano",
                       max(mae) FILTER (WHERE months_ahead = 5)  AS "jul do ano",
                       max(mae) FILTER (WHERE months_ahead = 0)  AS "dez do ano",
                       max(n_years) FILTER (WHERE months_ahead = 11) AS anos
                FROM marts.error_by_horizon WHERE source = 'Consenso'
                GROUP BY indicator ORDER BY indicator
            """),
        )
        section(
            "Bias in January (mean of realized - forecast; > 0 = market underestimated)",
            query(conn, """
                SELECT source, indicator, mean_error AS vies, mae, n_years AS anos
                FROM marts.error_by_horizon WHERE months_ahead = 11
                ORDER BY indicator, source
            """),
        )
        section(
            "Consensus vs Top 5: who landed closer (all months compared)",
            query(conn, """
                SELECT indicator,
                       count(*) AS comparacoes,
                       round(100.0 * avg((closer = 'Top 5')::int), 1)    AS "top5 mais perto %",
                       round(100.0 * avg((closer = 'Consenso')::int), 1) AS "consenso mais perto %",
                       round(avg(consensus_abs_error), 3) AS "erro medio consenso",
                       round(avg(top5_abs_error), 3)      AS "erro medio top5"
                FROM marts.consensus_vs_top5
                GROUP BY indicator ORDER BY indicator
            """),
        )
        section(
            "IPCA year by year (consensus)",
            query(conn, """
                SELECT ref_year AS ano, forecast_jan_prev_year AS "previsto jan ano anterior",
                       forecast_jan AS "previsto jan", realized AS realizado, error_jan AS erro
                FROM marts.year_summary
                WHERE source = 'Consenso' AND indicator = 'IPCA' ORDER BY ref_year
            """),
        )

        OUT.mkdir(parents=True, exist_ok=True)
        for table in MART_TABLES:
            query(conn, f"SELECT * FROM marts.{table}").to_csv(OUT / f"{table}.csv", **CSV_OPTIONS)
        print(f"\nCSV files written to {OUT}/")


if __name__ == "__main__":
    main()
