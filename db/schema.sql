-- =====================================================================
-- Bayou Health Partners: clinic operations schema (6 tables)
--
-- Conventions
--   * Surrogate keys are INTEGER PRIMARY KEY. (SQLite-specific: this
--     aliases the rowid. Standard SQL / Postgres would use an identity
--     column, e.g. INTEGER GENERATED ALWAYS AS IDENTITY.)
--   * Dates are ISO-8601 TEXT: 'YYYY-MM-DD' for dates,
--     'YYYY-MM-DD HH:MM:SS' for timestamps. (SQLite-specific: there is
--     no native DATE type. In Postgres these would be DATE / TIMESTAMP.)
--     ISO strings sort chronologically, so range filters and indexes work.
--   * Money is NUMERIC(10,2) (portable; SQLite stores it with NUMERIC
--     affinity).
--   * Tables are created parent-first so every FK target already exists.
-- =====================================================================

-- SQLite-specific: foreign keys are OFF by default and the setting is
-- per connection, so build_db, src/queries.py and the tests also set it.
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- Insurers. type is a fixed list, enforced by CHECK.
-- ---------------------------------------------------------------------
CREATE TABLE payers (
    payer_id    INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL UNIQUE,
    type        TEXT    NOT NULL
                CHECK (type IN ('Commercial', 'Medicare', 'Medicaid', 'Self-pay'))
);

-- ---------------------------------------------------------------------
-- The 6 clinic locations.
-- ---------------------------------------------------------------------
CREATE TABLE clinics (
    clinic_id   INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL UNIQUE,
    city        TEXT    NOT NULL,
    opened_date TEXT    NOT NULL
);

-- ---------------------------------------------------------------------
-- Providers belong to a home clinic. weekly_slot_capacity is the
-- denominator for the utilization report (report 2).
-- ---------------------------------------------------------------------
CREATE TABLE providers (
    provider_id          INTEGER PRIMARY KEY,
    clinic_id            INTEGER NOT NULL REFERENCES clinics (clinic_id),
    name                 TEXT    NOT NULL,
    specialty            TEXT    NOT NULL,
    hire_date            TEXT    NOT NULL,
    weekly_slot_capacity INTEGER NOT NULL CHECK (weekly_slot_capacity > 0)
);

-- ---------------------------------------------------------------------
-- Patients (synthetic). zip_code is TEXT so leading zeros survive.
-- primary_payer_id is the patient's *current* insurer; the payer actually
-- billed for a visit lives on claims (it can differ over time).
-- ---------------------------------------------------------------------
CREATE TABLE patients (
    patient_id       INTEGER PRIMARY KEY,
    birth_year       INTEGER NOT NULL CHECK (birth_year BETWEEN 1900 AND 2100),
    gender           TEXT    NOT NULL CHECK (gender IN ('Female', 'Male', 'Other')),
    zip_code         TEXT    NOT NULL CHECK (length(zip_code) = 5),
    primary_payer_id INTEGER NOT NULL REFERENCES payers (payer_id),
    created_date     TEXT    NOT NULL
);

-- ---------------------------------------------------------------------
-- Appointments. clinic_id is stored even though providers have a home
-- clinic: it records where the visit actually happened (providers can
-- float between sites) and lets reports filter by clinic without a join.
-- ---------------------------------------------------------------------
CREATE TABLE appointments (
    appointment_id INTEGER PRIMARY KEY,
    patient_id     INTEGER NOT NULL REFERENCES patients (patient_id),
    provider_id    INTEGER NOT NULL REFERENCES providers (provider_id),
    clinic_id      INTEGER NOT NULL REFERENCES clinics (clinic_id),
    booked_at      TEXT    NOT NULL,
    scheduled_at   TEXT    NOT NULL,
    status         TEXT    NOT NULL
                   CHECK (status IN ('Completed', 'No-show', 'Cancelled')),
    visit_type     TEXT    NOT NULL
                   CHECK (visit_type IN ('New Patient', 'Follow-up',
                                         'Annual Physical', 'Sick Visit')),
    CHECK (booked_at <= scheduled_at)
);

-- ---------------------------------------------------------------------
-- Claims: at most one per appointment (UNIQUE appointment_id).
-- Rule "claims exist only for Completed appointments" spans two tables,
-- which a CHECK cannot express (only a trigger could). It is enforced by
-- the data generator and verified by the data-sanity tests instead.
-- ---------------------------------------------------------------------
CREATE TABLE claims (
    claim_id       INTEGER PRIMARY KEY,
    appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments (appointment_id),
    payer_id       INTEGER NOT NULL REFERENCES payers (payer_id),
    billed_amount  NUMERIC(10,2) NOT NULL CHECK (billed_amount >= 0),
    allowed_amount NUMERIC(10,2)          CHECK (allowed_amount >= 0),
    status         TEXT    NOT NULL CHECK (status IN ('Paid', 'Denied', 'Pending')),
    denial_reason  TEXT,
    submitted_date TEXT    NOT NULL,
    paid_date      TEXT,
    CHECK (allowed_amount <= billed_amount),
    -- a denial reason is present exactly when the claim is Denied
    CHECK ((status =  'Denied' AND denial_reason IS NOT NULL)
        OR (status <> 'Denied' AND denial_reason IS NULL)),
    -- a paid date is present exactly when the claim is Paid
    CHECK ((status =  'Paid' AND paid_date IS NOT NULL)
        OR (status <> 'Paid' AND paid_date IS NULL)),
    CHECK (paid_date >= submitted_date)
);

-- =====================================================================
-- Indexes, one per access path the 5 reports use.
-- PKs and claims.appointment_id (UNIQUE) are indexed automatically; the
-- latter serves the claims -> appointments join used when reports 3-5
-- filter claims by clinic or visit date.
-- Small lookup tables (clinics, payers, providers) are not indexed: a
-- full scan of a few dozen rows is cheaper than an index lookup.
-- Honest caveat: at ~40K rows SQLite would scan in milliseconds anyway;
-- these show the access paths that matter at production scale.
-- =====================================================================

-- Reports 1 & 5, one clinic selected: equality on clinic_id, range on
-- scheduled_at. status is included so no-show / completed counts are
-- answered from the index alone (a covering index).
CREATE INDEX idx_appt_clinic_sched
    ON appointments (clinic_id, scheduled_at, status);

-- Reports 1 & 5, "All clinics" (:clinic_id is NULL): the index above
-- starts with clinic_id, so it can't serve a date-only range.
CREATE INDEX idx_appt_sched
    ON appointments (scheduled_at, status);

-- Report 2: completed visits per provider in a date range. Also covers
-- the provider_id foreign key.
CREATE INDEX idx_appt_provider_sched
    ON appointments (provider_id, scheduled_at, status);

-- Report 3 (denial rate by payer) and report 4 (A/R grouped by payer):
-- group by payer, count/sum by status.
CREATE INDEX idx_claims_payer_status
    ON claims (payer_id, status);

-- Report 4: find unpaid (Pending) claims and age them by submitted_date.
CREATE INDEX idx_claims_status_submitted
    ON claims (status, submitted_date);

-- Report 5: collected dollars by month of payment.
CREATE INDEX idx_claims_paid_date
    ON claims (paid_date);
