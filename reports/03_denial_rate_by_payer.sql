-- =====================================================================
-- Report 3: Claim denial rate by payer
-- Question: which insurers deny the most claims, why, and for how much?
--
-- Parameters (applied to the claim's visit, via appointments)
--   :clinic_id   clinic where the visit happened; NULL = all clinics
--   :start_date  first visit date included, 'YYYY-MM-DD'
--   :end_date    last visit date included (inclusive), 'YYYY-MM-DD'
--
-- Definition
--   denial_rate    = denied claims / all claims for the payer
--   denied_dollars = billed amount of denied claims
--   top_denial_reason = most frequent reason (ties broken alphabetically
--                       so the result is deterministic)
--
-- Columns: payer_name, payer_type, claims, denied_claims, denial_rate,
--          denied_dollars, top_denial_reason, top_reason_count
-- =====================================================================
WITH filtered AS (
    SELECT cl.payer_id, cl.status, cl.billed_amount, cl.denial_reason
    FROM claims cl
    JOIN appointments a ON a.appointment_id = cl.appointment_id
    WHERE (:clinic_id IS NULL OR a.clinic_id = :clinic_id)
      AND a.scheduled_at >= :start_date
      -- SQLite-specific: date(x, '+1 day') (Postgres: :end_date::date + 1).
      AND a.scheduled_at <  date(:end_date, '+1 day')
),
by_payer AS (
    SELECT payer_id,
           COUNT(*) AS claims,
           SUM(CASE WHEN status = 'Denied' THEN 1 ELSE 0 END) AS denied_claims,
           SUM(CASE WHEN status = 'Denied' THEN billed_amount ELSE 0 END) AS denied_dollars
    FROM filtered
    GROUP BY payer_id
),
reasons AS (
    SELECT payer_id,
           denial_reason,
           COUNT(*) AS n,
           ROW_NUMBER() OVER (PARTITION BY payer_id
                              ORDER BY COUNT(*) DESC, denial_reason) AS rn
    FROM filtered
    WHERE status = 'Denied'
    GROUP BY payer_id, denial_reason
)
SELECT p.name AS payer_name,
       p.type AS payer_type,
       b.claims,
       b.denied_claims,
       ROUND(1.0 * b.denied_claims / b.claims, 4) AS denial_rate,
       ROUND(b.denied_dollars, 2)                 AS denied_dollars,
       r.denial_reason                            AS top_denial_reason,
       COALESCE(r.n, 0)                           AS top_reason_count
FROM by_payer b
JOIN payers p ON p.payer_id = b.payer_id
LEFT JOIN reasons r ON r.payer_id = b.payer_id AND r.rn = 1
ORDER BY denial_rate DESC, payer_name;
