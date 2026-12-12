-- Phase 3: metric views for the Hillstrom e-mail experiment.
-- Run by src/run_sql_metrics.py. Safe to rerun: views are dropped and rebuilt.
--
-- v_customers        one row per customer, plus derived segment columns
-- v_group_metrics    one row per experiment group (Mens / Womens / No E-Mail)
-- v_segment_metrics  one row per (segment dimension, level, experiment group)

DROP VIEW IF EXISTS v_segment_metrics;
DROP VIEW IF EXISTS v_group_metrics;
DROP VIEW IF EXISTS v_customers;


-- ---------------------------------------------------------------
-- Base view: add easy-to-read segment columns once, reuse everywhere
-- ---------------------------------------------------------------
CREATE VIEW v_customers AS
SELECT
    h.*,
    -- Group the 12 recency months into quarters
    CASE
        WHEN recency BETWEEN 1 AND 3  THEN '1) 1-3 months'
        WHEN recency BETWEEN 4 AND 6  THEN '2) 4-6 months'
        WHEN recency BETWEEN 7 AND 9  THEN '3) 7-9 months'
        ELSE                               '4) 10-12 months'
    END AS recency_bucket,
    -- Every customer bought men's items, women's items, or both last year
    CASE
        WHEN mens = 1 AND womens = 1 THEN 'Both'
        WHEN mens = 1                THEN 'Mens only'
        ELSE                              'Womens only'
    END AS past_buyer_type,
    CASE WHEN newbie = 1 THEN 'New (last 12 months)' ELSE 'Existing' END AS newbie_label
FROM hillstrom AS h;


-- ---------------------------------------------------------------
-- Headline metrics per experiment group
-- ---------------------------------------------------------------
-- AVG of a 0/1 column = share of customers with a 1, i.e. a rate.
-- ::numeric avoids integer division (in SQL, 1/3 = 0).
CREATE VIEW v_group_metrics AS
SELECT
    segment                                        AS experiment_group,
    COUNT(*)                                       AS customers,
    SUM(visit)                                     AS visits,
    SUM(conversion)                                AS conversions,
    AVG(visit::numeric)                            AS visit_rate,
    AVG(conversion::numeric)                       AS conversion_rate,
    SUM(spend)                                     AS total_revenue,
    AVG(spend)                                     AS spend_per_customer,
    STDDEV_SAMP(spend)                             AS spend_sd,
    -- NULLIF protects against dividing by zero if a group had no buyers
    SUM(spend) / NULLIF(SUM(conversion), 0)        AS spend_per_converter
FROM hillstrom
GROUP BY segment;


-- ---------------------------------------------------------------
-- Same metrics, split by customer segment (used in Phase 5)
-- ---------------------------------------------------------------
-- Long format: each dimension is stacked with UNION ALL, so one view
-- covers every segment type and is easy to filter.
CREATE VIEW v_segment_metrics AS
WITH stacked AS (
    SELECT 'zip_code'        AS dimension, zip_code        AS level, segment, visit, conversion, spend FROM v_customers
    UNION ALL
    SELECT 'channel',                      channel,                  segment, visit, conversion, spend FROM v_customers
    UNION ALL
    SELECT 'history_segment',              history_segment,          segment, visit, conversion, spend FROM v_customers
    UNION ALL
    SELECT 'past_buyer_type',              past_buyer_type,          segment, visit, conversion, spend FROM v_customers
    UNION ALL
    SELECT 'newbie',                       newbie_label,             segment, visit, conversion, spend FROM v_customers
    UNION ALL
    SELECT 'recency_bucket',               recency_bucket,           segment, visit, conversion, spend FROM v_customers
)
SELECT
    dimension,
    level,
    segment                                        AS experiment_group,
    COUNT(*)                                       AS customers,
    SUM(visit)                                     AS visits,
    SUM(conversion)                                AS conversions,
    AVG(visit::numeric)                            AS visit_rate,
    AVG(conversion::numeric)                       AS conversion_rate,
    SUM(spend)                                     AS total_revenue,
    AVG(spend)                                     AS spend_per_customer,
    STDDEV_SAMP(spend)                             AS spend_sd,
    SUM(spend) / NULLIF(SUM(conversion), 0)        AS spend_per_converter
FROM stacked
GROUP BY dimension, level, segment;
