-- Marts: tables the dashboard reads. Rebuilt from scratch on every run.

CREATE SCHEMA IF NOT EXISTS marts;

-- Every monthly forecast next to what actually happened.
-- error = realized - forecast  (positive: the market UNDERestimated the indicator)
DROP TABLE IF EXISTS marts.forecast_errors CASCADE;
CREATE TABLE marts.forecast_errors AS
SELECT f.source,
       f.indicator,
       f.ref_year,
       f.survey_date,
       f.survey_month,
       f.months_ahead,
       f.forecast,
       r.realized,
       r.realized - f.forecast       AS error,
       abs(r.realized - f.forecast)  AS abs_error
FROM staging.forecasts_monthly f
JOIN staging.realized_annual r USING (indicator, ref_year)
WHERE f.months_ahead >= 0;

-- How accuracy improves as the year end gets closer.
DROP TABLE IF EXISTS marts.error_by_horizon;
CREATE TABLE marts.error_by_horizon AS
SELECT source,
       indicator,
       months_ahead,
       count(*)                                 AS n_years,
       round(avg(error), 3)                     AS mean_error,  -- bias
       round(avg(abs_error), 3)                 AS mae,
       round(sqrt(avg(error * error)), 3)       AS rmse
FROM marts.forecast_errors
GROUP BY source, indicator, months_ahead;

-- Per year: forecast made in January of the year before, in January of the year itself, and the outcome.
DROP TABLE IF EXISTS marts.year_summary;
CREATE TABLE marts.year_summary AS
SELECT source,
       indicator,
       ref_year,
       max(forecast) FILTER (WHERE months_ahead = 23) AS forecast_jan_prev_year,
       max(forecast) FILTER (WHERE months_ahead = 11) AS forecast_jan,
       max(realized)                                  AS realized,
       max(error)    FILTER (WHERE months_ahead = 11) AS error_jan
FROM marts.forecast_errors
GROUP BY source, indicator, ref_year;

-- Same indicator, year and survey month: who landed closer, the consensus or the Top 5?
DROP TABLE IF EXISTS marts.consensus_vs_top5;
CREATE TABLE marts.consensus_vs_top5 AS
SELECT c.indicator,
       c.ref_year,
       c.months_ahead,
       c.forecast   AS consensus_forecast,
       t.forecast   AS top5_forecast,
       c.realized,
       c.abs_error  AS consensus_abs_error,
       t.abs_error  AS top5_abs_error,
       CASE
           WHEN t.abs_error < c.abs_error THEN 'Top 5'
           WHEN t.abs_error > c.abs_error THEN 'Consenso'
           ELSE 'Empate'
       END          AS closer
FROM marts.forecast_errors c
JOIN marts.forecast_errors t
  ON  t.indicator = c.indicator
  AND t.ref_year = c.ref_year
  AND t.months_ahead = c.months_ahead
WHERE c.source = 'Consenso'
  AND t.source = 'Top 5';
