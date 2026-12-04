-- =====================================================================
-- Report 4: Accounts receivable aging
-- Question: how much money is still uncollected, and how old is it?
--
-- Parameters
--   :clinic_id   clinic where the visit happened; NULL = all clinics
--   :start_date  first visit date included, 'YYYY-MM-DD'
--   :end_date    last visit date included AND the "as of" date the
--                A/R is measured on (inclusive), 'YYYY-MM-DD'
--
-- Definition (point-in-time A/R as of :end_date)
--   A claim is unpaid on :end_date if it was submitted on or before that
--   day and is either still Pending, or was Paid only after :end_date.
--   Denied claims are excluded: they are written off / reworked, not
--   waiting for payment (and no denial date is stored to age them by).
--   Unpaid dollars = billed_amount (the allowed amount isn't known until
--   the payer pays). Age = days from submitted_date to :end_date.
--   Buckets: 0-30, 31-60, 61-90, 90+ days.
--
-- Columns: payer_name, bucket_0_30, bucket_31_60, bucket_61_90,
--          bucket_90_plus, total_unpaid, unpaid_claims
-- =====================================================================
WITH open_claims AS (
    SELECT cl.payer_id,
           cl.billed_amount,
           -- SQLite-specific: julianday() for a day difference
           -- (Postgres: :end_date::date - submitted_date).
           julianday(:end_date) - julianday(cl.submitted_date) AS age_days
    FROM claims cl
    JOIN appointments a ON a.appointment_id = cl.appointment_id
    WHERE (:clinic_id IS NULL OR a.clinic_id = :clinic_id)
      AND a.scheduled_at >= :start_date
      -- SQLite-specific: date(x, '+1 day') (Postgres: :end_date::date + 1).
      AND a.scheduled_at <  date(:end_date, '+1 day')
      AND cl.submitted_date <= :end_date
      AND (cl.status = 'Pending'
           OR (cl.status = 'Paid' AND cl.paid_date > :end_date))
)
-- Conditional SUMs pivot the buckets into columns (portable SQL).
SELECT p.name AS payer_name,
       ROUND(SUM(CASE WHEN age_days <= 30 THEN billed_amount ELSE 0 END), 2) AS bucket_0_30,
       ROUND(SUM(CASE WHEN age_days > 30 AND age_days <= 60
                      THEN billed_amount ELSE 0 END), 2)                     AS bucket_31_60,
       ROUND(SUM(CASE WHEN age_days > 60 AND age_days <= 90
                      THEN billed_amount ELSE 0 END), 2)                     AS bucket_61_90,
       ROUND(SUM(CASE WHEN age_days > 90 THEN billed_amount ELSE 0 END), 2)  AS bucket_90_plus,
       ROUND(SUM(billed_amount), 2)                                          AS total_unpaid,
       COUNT(*)                                                              AS unpaid_claims
FROM open_claims o
JOIN payers p ON p.payer_id = o.payer_id
GROUP BY p.name
ORDER BY total_unpaid DESC, payer_name;
