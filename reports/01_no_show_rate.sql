-- =====================================================================
-- Report 1: No-show rate
-- Question: where are we losing appointments?
--
-- Parameters
--   :clinic_id   clinic where the visit was scheduled; NULL = all clinics
--   :start_date  first visit date included, 'YYYY-MM-DD'
--   :end_date    last visit date included (inclusive), 'YYYY-MM-DD'
--
-- Definition
--   no_show_rate = no-shows / (completed + no-shows). Cancelled visits are
--   left out: the slot was released in advance, so it wasn't "lost".
--
-- Output: two breakdowns stacked with UNION ALL, told apart by `breakdown`
--   'clinic_month' : one row per clinic per month (lead_time_bucket NULL)
--   'lead_time'    : one row per booking lead-time bucket (clinic/month NULL)
-- Columns: breakdown, clinic_name, month, lead_time_bucket,
--          kept_or_missed, no_shows, no_show_rate
-- =====================================================================
WITH visits AS (
    SELECT a.clinic_id,
           -- SQLite-specific: dates are ISO text, so the first 7 characters
           -- are 'YYYY-MM' (Postgres: to_char(scheduled_at, 'YYYY-MM')).
           substr(a.scheduled_at, 1, 7) AS month,
           -- SQLite-specific: julianday() for a day difference
           -- (Postgres: scheduled_at::date - booked_at::date).
           julianday(date(a.scheduled_at)) - julianday(date(a.booked_at)) AS lead_days,
           CASE WHEN a.status = 'No-show' THEN 1 ELSE 0 END AS is_no_show
    FROM appointments a
    WHERE a.status IN ('Completed', 'No-show')
      AND (:clinic_id IS NULL OR a.clinic_id = :clinic_id)
      AND a.scheduled_at >= :start_date
      -- SQLite-specific: date(x, '+1 day') (Postgres: :end_date::date + 1).
      -- Comparing the raw column (no function on it) keeps the index usable.
      AND a.scheduled_at <  date(:end_date, '+1 day')
),
stacked AS (
SELECT 'clinic_month'                            AS breakdown,
       c.name                                    AS clinic_name,
       v.month                                   AS month,
       NULL                                      AS lead_time_bucket,
       COUNT(*)                                  AS kept_or_missed,
       SUM(v.is_no_show)                         AS no_shows,
       ROUND(1.0 * SUM(v.is_no_show) / COUNT(*), 4) AS no_show_rate,
       1                                         AS section_order,
       0                                         AS bucket_order
FROM visits v
JOIN clinics c ON c.clinic_id = v.clinic_id
GROUP BY c.name, v.month

UNION ALL

SELECT 'lead_time',
       NULL,
       NULL,
       bucket,
       COUNT(*),
       SUM(is_no_show),
       ROUND(1.0 * SUM(is_no_show) / COUNT(*), 4),
       2,
       MIN(bucket_order)
FROM (SELECT is_no_show,
             CASE WHEN lead_days <= 7  THEN '0-7 days'
                  WHEN lead_days <= 30 THEN '8-30 days'
                  ELSE '31+ days' END AS bucket,
             CASE WHEN lead_days <= 7  THEN 1
                  WHEN lead_days <= 30 THEN 2
                  ELSE 3 END AS bucket_order
      FROM visits) b
GROUP BY bucket
)
SELECT breakdown, clinic_name, month, lead_time_bucket,
       kept_or_missed, no_shows, no_show_rate
FROM stacked
ORDER BY section_order, clinic_name, month, bucket_order;
