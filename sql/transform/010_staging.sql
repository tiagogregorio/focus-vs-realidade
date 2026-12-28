-- Staging layer: cleaned views over raw, using the exact definitions the Focus survey asks for.

CREATE SCHEMA IF NOT EXISTS staging;

-- Realized value of each indicator per calendar year. Only completed years.
--   IPCA:   12-month IPCA in December (SGS 13522).
--   Selic:  Copom target on the last observation of the year (SGS 432).
--   Câmbio: since 2021 Focus asks for the December average of PTAX sell (SGS 1);
--           up to 2020 it asked for the last business day of the year.
--   PIB:    real GDP growth for the year (SGS 7326). First releases are revised later.
CREATE OR REPLACE VIEW staging.realized_annual AS
WITH sgs AS (
    SELECT series_code, ref_date, value, extract(year FROM ref_date)::int AS ref_year
    FROM raw.sgs_series
),
realized AS (
    SELECT 'IPCA'::text AS indicator, ref_year, value AS realized
    FROM sgs
    WHERE series_code = 13522 AND extract(month FROM ref_date) = 12

    UNION ALL
    SELECT 'Selic', ref_year, value
    FROM (
        SELECT ref_year, value, row_number() OVER (PARTITION BY ref_year ORDER BY ref_date DESC) AS rn
        FROM sgs WHERE series_code = 432
    ) last_obs
    WHERE rn = 1

    UNION ALL
    SELECT 'Câmbio', ref_year, avg(value)
    FROM sgs
    WHERE series_code = 1 AND ref_year >= 2021 AND extract(month FROM ref_date) = 12
    GROUP BY ref_year

    UNION ALL
    SELECT 'Câmbio', ref_year, value
    FROM (
        SELECT ref_year, value, row_number() OVER (PARTITION BY ref_year ORDER BY ref_date DESC) AS rn
        FROM sgs WHERE series_code = 1 AND ref_year <= 2020
    ) last_obs
    WHERE rn = 1

    UNION ALL
    SELECT 'PIB Total', ref_year, value
    FROM sgs
    WHERE series_code = 7326
)
SELECT indicator, ref_year, realized
FROM realized
WHERE ref_year < extract(year FROM current_date);

-- One forecast per source, indicator, target year and survey month (the month's last survey).
--   Consenso: all respondents who updated in the last 30 days (calc_base = 0), as in the weekly report.
--   Top 5:    the BCB long-term ranking group (calc_type = 'L'), the one built on annual forecasts.
-- months_ahead = months between the survey month and December of the target year
--   (0 = survey in December of that year, 11 = January of that year, 23 = January of the previous year).
CREATE OR REPLACE VIEW staging.forecasts_monthly AS
WITH unioned AS (
    SELECT 'Consenso'::text AS source, indicator, ref_year, survey_date, median
    FROM raw.focus_annual
    WHERE calc_base = 0 AND indicator_detail = ''

    UNION ALL
    SELECT 'Top 5', indicator, ref_year, survey_date, median
    FROM raw.focus_top5_annual
    WHERE calc_type = 'L' AND indicator_detail = ''
),
ranked AS (
    SELECT *,
           row_number() OVER (
               PARTITION BY source, indicator, ref_year, date_trunc('month', survey_date)
               ORDER BY survey_date DESC
           ) AS rn
    FROM unioned
    WHERE median IS NOT NULL
)
SELECT source,
       indicator,
       ref_year,
       survey_date,
       date_trunc('month', survey_date)::date AS survey_month,
       (ref_year * 12 + 12)
         - (extract(year FROM survey_date)::int * 12 + extract(month FROM survey_date)::int) AS months_ahead,
       median AS forecast
FROM ranked
WHERE rn = 1;
