-- =====================================================================
-- Report 5: Monthly revenue & volume trend
-- Question: how are visits and collections moving month to month?
--
-- Parameters
--   :clinic_id   clinic where the visit happened; NULL = all clinics
--   :start_date  first date included, 'YYYY-MM-DD'
--   :end_date    last date included (inclusive), 'YYYY-MM-DD'
--
-- Definition
--   completed_visits  = Completed appointments, by month of the visit
--   collected_dollars = allowed_amount of Paid claims, by month of
--                       PAYMENT (cash basis). Payments lag visits by 2-6
--                       weeks, so the first month in a range shows little
--                       cash and collections trail the visit curve.
--   *_mom_change / *_mom_pct = change vs the previous month in the range
--                       (NULL for the first month).
--
-- Columns: month, completed_visits, collected_dollars, visits_mom_change,
--          visits_mom_pct, collected_mom_change, collected_mom_pct
-- =====================================================================
WITH visits AS (
    -- SQLite-specific: substr() of ISO text gives 'YYYY-MM'
    -- (Postgres: to_char(scheduled_at, 'YYYY-MM')).
    SELECT substr(a.scheduled_at, 1, 7) AS month, COUNT(*) AS completed_visits
    FROM appointments a
    WHERE a.status = 'Completed'
      AND (:clinic_id IS NULL OR a.clinic_id = :clinic_id)
      AND a.scheduled_at >= :start_date
      -- SQLite-specific: date(x, '+1 day') (Postgres: :end_date::date + 1).
      AND a.scheduled_at <  date(:end_date, '+1 day')
    GROUP BY substr(a.scheduled_at, 1, 7)
),
collections AS (
    SELECT substr(cl.paid_date, 1, 7) AS month, SUM(cl.allowed_amount) AS collected
    FROM claims cl
    JOIN appointments a ON a.appointment_id = cl.appointment_id
    WHERE cl.status = 'Paid'
      AND (:clinic_id IS NULL OR a.clinic_id = :clinic_id)
      AND cl.paid_date BETWEEN :start_date AND :end_date
    GROUP BY substr(cl.paid_date, 1, 7)
),
months AS (
    SELECT month FROM visits
    UNION
    SELECT month FROM collections
),
monthly AS (
    SELECT m.month,
           COALESCE(v.completed_visits, 0)   AS completed_visits,
           ROUND(COALESCE(c.collected, 0), 2) AS collected_dollars
    FROM months m
    LEFT JOIN visits v      ON v.month = m.month
    LEFT JOIN collections c ON c.month = m.month
),
with_prev AS (
    SELECT month, completed_visits, collected_dollars,
           LAG(completed_visits)  OVER (ORDER BY month) AS prev_visits,
           LAG(collected_dollars) OVER (ORDER BY month) AS prev_collected
    FROM monthly
)
SELECT month,
       completed_visits,
       collected_dollars,
       completed_visits - prev_visits                                AS visits_mom_change,
       ROUND(1.0 * (completed_visits - prev_visits)
             / NULLIF(prev_visits, 0), 4)                            AS visits_mom_pct,
       ROUND(collected_dollars - prev_collected, 2)                  AS collected_mom_change,
       ROUND((collected_dollars - prev_collected)
             / NULLIF(prev_collected, 0), 4)                         AS collected_mom_pct
FROM with_prev
ORDER BY month;
