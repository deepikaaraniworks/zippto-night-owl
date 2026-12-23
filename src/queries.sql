-- Tables: raw_orders, orders (cleaned, delivered), stores, assignment, costs, rider_cost
-- View post = cleaned orders since launch with period = 'night' (00:00-04:00 IST) or 'day'

-- Q1 Delivered orders after cleaning
SELECT COUNT(*) AS delivered_orders FROM orders;

-- Q2 Net GMV by city since launch
SELECT city, ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv FROM post GROUP BY city ORDER BY net_gmv DESC;

-- Q3 Night share of orders since launch (%)
SELECT ROUND(100.0 * AVG(period = 'night'), 2) AS night_share_pct FROM post;

-- Q4 Average order value
SELECT period, ROUND(AVG(gmv), 2) AS aov FROM post GROUP BY period;

-- Q5 On-time %
SELECT period, ROUND(100.0 * AVG(delivered_minutes <= promised_minutes), 2) AS on_time_pct FROM post GROUP BY period;

-- Q6 Contribution margin per order
WITH v AS (
  SELECT p.period, SUM(c.margin_rate * (p.gmv - p.discount) + p.delivery_fee - r.rider_cost_per_order - c.packaging) AS m,
         COUNT(*) AS n
  FROM post p JOIN costs c JOIN rider_cost r ON r.hour = p.hour GROUP BY p.period),
s AS (
  SELECT (SELECT COUNT(*) FROM stores WHERE night_enabled)
         * (SELECT CAST(julianday(MAX(date(created_at_ist))) - julianday('2026-09-28') AS INT) + 1 FROM post)
         * night_store_cost AS store_cost FROM costs)
SELECT period, ROUND((m - CASE WHEN period = 'night' THEN store_cost ELSE 0 END) / n, 2) AS margin_per_order FROM v JOIN s;

-- Q7 Night contribution margin per order by city (most negative first)
WITH v AS (
  SELECT p.city, SUM(c.margin_rate * (p.gmv - p.discount) + p.delivery_fee - r.rider_cost_per_order - c.packaging) AS m,
         COUNT(*) AS n
  FROM post p JOIN costs c JOIN rider_cost r ON r.hour = p.hour WHERE p.period = 'night' GROUP BY p.city),
d AS (SELECT CAST(julianday(MAX(date(created_at_ist))) - julianday('2026-09-28') AS INT) + 1 AS nights FROM post),
s AS (SELECT city, COUNT(*) AS stores FROM stores WHERE night_enabled GROUP BY city)
SELECT v.city, ROUND((v.m - s.stores * d.nights * c.night_store_cost) / v.n, 2) AS night_margin_per_order
FROM v JOIN s ON s.city = v.city JOIN d JOIN costs c ORDER BY night_margin_per_order;

-- Q8 Night repeat rate (%)
SELECT ROUND(100.0 * AVG(n >= 2), 2) AS night_repeat_pct, COUNT(*) AS night_customers
FROM (SELECT customer_id, COUNT(*) AS n FROM post WHERE period = 'night' GROUP BY customer_id);

-- Q9 Refund rate (% of GMV)
SELECT period, ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct FROM post GROUP BY period;

-- Q10 Duplicate order rows removed
SELECT COUNT(*) - COUNT(DISTINCT order_id || '|' || status) AS duplicate_rows FROM raw_orders;

-- Q11 Raw rows stamped in UTC
SELECT COUNT(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';

-- Q12 Night orders per assigned user since launch, and lift (%)
WITH g AS (
  SELECT a.experiment_group AS grp, COUNT(DISTINCT a.customer_id) AS users, COUNT(p.order_id) AS night_orders
  FROM assignment a LEFT JOIN post p ON p.customer_id = a.customer_id AND p.period = 'night'
  GROUP BY grp)
SELECT f.users AS free_users, f.night_orders AS free_orders, ROUND(1.0 * f.night_orders / f.users, 4) AS free_per_user,
       c.users AS control_users, c.night_orders AS control_orders, ROUND(1.0 * c.night_orders / c.users, 4) AS control_per_user,
       ROUND(100.0 * ((1.0 * f.night_orders / f.users) / (1.0 * c.night_orders / c.users) - 1), 2) AS lift_pct
FROM g f JOIN g c ON f.grp = 'free_delivery' AND c.grp = 'control';
