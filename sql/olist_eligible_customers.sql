-- Phase 6 (READ-ONLY, run against the Olist database by src/olist_baseline.py).
-- SELECT only: nothing is created or changed in the Olist database.
--
-- Two simple reads of the Olist project's own views (same repeat definition
-- and 180-day cut-off as its README). They are joined in pandas, because
-- joining these views inside PostgreSQL picked a very slow nested-loop plan.

-- name: customers
-- One row per in-window first-time customer.
-- days_to_second = days from first purchase date to the first LATER calendar
-- date with a delivered order (NULL if they never came back).
SELECT customer_unique_id,
       first_purchase_date,
       second_purchase_date - first_purchase_date AS days_to_second,
       eligible_180d,
       is_repeat_180d
FROM analysis.v_customers
WHERE in_window_cohort;

-- name: orders
-- Delivered orders, to add up each customer's FIRST-DAY product value
-- (what we would know at contact time; same-day extra orders are a split
-- basket, not a return).
SELECT customer_unique_id,
       purchase_date,
       product_value
FROM analysis.v_orders;
