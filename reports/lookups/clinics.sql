-- Lookup: clinics for the dashboard's clinic filter.
-- Ordered by clinic_id so each clinic keeps the same chart color
-- no matter which filter is applied.
SELECT clinic_id, name
FROM clinics
ORDER BY clinic_id;
