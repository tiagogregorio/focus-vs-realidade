-- Raw layer: data exactly as extracted from the BCB APIs, one row per natural key.
-- Idempotent: safe to run on every pipeline execution.

CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.sgs_series (
    series_code  integer     NOT NULL,
    ref_date     date        NOT NULL,
    value        numeric,
    loaded_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (series_code, ref_date)
);

CREATE TABLE IF NOT EXISTS raw.focus_annual (
    indicator         text        NOT NULL,
    indicator_detail  text        NOT NULL DEFAULT '',
    survey_date       date        NOT NULL,
    ref_year          integer     NOT NULL,
    calc_base         smallint    NOT NULL,
    mean              numeric,
    median            numeric,
    std_dev           numeric,
    min_value         numeric,
    max_value         numeric,
    n_respondents     integer,
    loaded_at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (indicator, indicator_detail, survey_date, ref_year, calc_base)
);

CREATE TABLE IF NOT EXISTS raw.focus_top5_annual (
    indicator         text        NOT NULL,
    indicator_detail  text        NOT NULL DEFAULT '',
    survey_date       date        NOT NULL,
    ref_year          integer     NOT NULL,
    calc_type         text        NOT NULL DEFAULT '',
    mean              numeric,
    median            numeric,
    std_dev           numeric,
    min_value         numeric,
    max_value         numeric,
    loaded_at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (indicator, indicator_detail, survey_date, ref_year, calc_type)
);
