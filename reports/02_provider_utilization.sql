-- =====================================================================
-- Report 2: Provider utilization
-- Question: which providers are overbooked or underused?
--
-- Parameters
--   :clinic_id   provider's HOME clinic; NULL = all clinics. All of the
--                provider's completed visits count, including the few
--                they did while floating to another site.
--   :start_date  first visit date included, 'YYYY-MM-DD'
--   :end_date    last visit date included (inclusive), 'YYYY-MM-DD'
--
-- Definition
--   available_slots = weekly_slot_capacity * weeks in the date range
--   utilization     = completed visits / available_slots
--   flag            = 'Overbooked' above 100%, 'Underused' below 60%,
--                     otherwise 'Normal'
--
-- Columns: utilization_rank, provider_name, clinic_name, specialty,
--          weekly_slot_capacity, completed_visits, available_slots,
--          utilization, flag
-- =====================================================================
WITH params AS (
    -- SQLite-specific: julianday() for a day count
    -- (Postgres: (:end_date::date - :start_date::date + 1) / 7.0).
    SELECT (julianday(:end_date) - julianday(:start_date) + 1) / 7.0 AS weeks
),
completed AS (
    SELECT a.provider_id, COUNT(*) AS completed_visits
    FROM appointments a
    WHERE a.status = 'Completed'
      AND a.scheduled_at >= :start_date
      -- SQLite-specific: date(x, '+1 day') (Postgres: :end_date::date + 1).
      AND a.scheduled_at <  date(:end_date, '+1 day')
    GROUP BY a.provider_id
),
util AS (
    SELECT p.name                          AS provider_name,
           c.name                          AS clinic_name,
           p.specialty,
           p.weekly_slot_capacity,
           COALESCE(cv.completed_visits, 0) AS completed_visits,
           ROUND(p.weekly_slot_capacity * pr.weeks, 1) AS available_slots,
           ROUND(COALESCE(cv.completed_visits, 0)
                 / (p.weekly_slot_capacity * pr.weeks), 4) AS utilization
    FROM providers p
    CROSS JOIN params pr
    JOIN clinics c ON c.clinic_id = p.clinic_id
    LEFT JOIN completed cv ON cv.provider_id = p.provider_id
    WHERE (:clinic_id IS NULL OR p.clinic_id = :clinic_id)
)
SELECT RANK() OVER (ORDER BY utilization DESC) AS utilization_rank,
       provider_name,
       clinic_name,
       specialty,
       weekly_slot_capacity,
       completed_visits,
       available_slots,
       utilization,
       CASE WHEN utilization > 1.00 THEN 'Overbooked'
            WHEN utilization < 0.60 THEN 'Underused'
            ELSE 'Normal' END AS flag
FROM util
ORDER BY utilization_rank, provider_name;
