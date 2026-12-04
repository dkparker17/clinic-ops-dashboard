"""Data sanity tests: build the full DB once into a temp folder and check it.

Covers row counts, referential integrity, business rules (claims only for
completed visits, date ordering) and that the built-in patterns show up.
No-show rate here = no-shows / (completed + no-shows); cancelled visits are
excluded because the slot was released in advance.
"""
import sqlite3

import pytest

from scripts.build_db import build
from scripts.generate_data import (AS_OF_DATE, END_DATE, HIGH_DENIAL_PAYER_ID, START_DATE,
                                   WEAK_CLINIC_ID, generate)

NO_SHOW_RATE = "AVG(CASE WHEN status = 'No-show' THEN 1.0 ELSE 0.0 END)"


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    db_path = tmp_path_factory.mktemp("db") / "clinic.db"
    build(db_path)
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    yield con
    con.close()


def scalar(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()[0]


# ---------------------------------------------------------------- row counts
@pytest.mark.parametrize("table, lo, hi", [
    ("clinics", 6, 6),
    ("payers", 8, 8),
    ("providers", 25, 35),
    ("patients", 4_500, 5_500),
    ("appointments", 36_000, 44_000),
    ("claims", 27_000, 33_000),
])
def test_row_counts_in_range(conn, table, lo, hi):
    assert lo <= scalar(conn, f"SELECT COUNT(*) FROM {table}") <= hi


# ------------------------------------------------------- referential integrity
def test_no_foreign_key_violations(conn):
    # SQLite-specific: lists every row whose FK has no parent.
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize("child, fk, parent, pk", [
    ("providers", "clinic_id", "clinics", "clinic_id"),
    ("patients", "primary_payer_id", "payers", "payer_id"),
    ("appointments", "patient_id", "patients", "patient_id"),
    ("appointments", "provider_id", "providers", "provider_id"),
    ("appointments", "clinic_id", "clinics", "clinic_id"),
    ("claims", "appointment_id", "appointments", "appointment_id"),
    ("claims", "payer_id", "payers", "payer_id"),
])
def test_no_orphans(conn, child, fk, parent, pk):
    orphans = scalar(conn, f"""
        SELECT COUNT(*) FROM {child} c
        LEFT JOIN {parent} p ON p.{pk} = c.{fk}
        WHERE p.{pk} IS NULL""")
    assert orphans == 0


# ------------------------------------------------------------ business rules
def test_claims_only_for_completed_appointments(conn):
    assert scalar(conn, """
        SELECT COUNT(*) FROM claims c
        JOIN appointments a ON a.appointment_id = c.appointment_id
        WHERE a.status <> 'Completed'""") == 0


def test_every_completed_appointment_has_a_claim(conn):
    assert scalar(conn, """
        SELECT COUNT(*) FROM appointments a
        LEFT JOIN claims c ON c.appointment_id = a.appointment_id
        WHERE a.status = 'Completed' AND c.claim_id IS NULL""") == 0


def test_paid_date_not_before_submitted(conn):
    assert scalar(conn, "SELECT COUNT(*) FROM claims WHERE paid_date < submitted_date") == 0


def test_submitted_on_or_after_visit(conn):
    assert scalar(conn, """
        SELECT COUNT(*) FROM claims c
        JOIN appointments a ON a.appointment_id = c.appointment_id
        WHERE c.submitted_date < substr(a.scheduled_at, 1, 10)""") == 0


def test_claim_dates_not_after_snapshot(conn):
    as_of = AS_OF_DATE.isoformat()
    assert scalar(conn, """
        SELECT COUNT(*) FROM claims
        WHERE submitted_date > ? OR paid_date > ?""", (as_of, as_of)) == 0


def test_visits_inside_window_on_weekdays(conn):
    lo, hi = scalar(conn, "SELECT MIN(scheduled_at) FROM appointments"), \
        scalar(conn, "SELECT MAX(scheduled_at) FROM appointments")
    assert lo[:10] >= START_DATE.isoformat() and hi[:10] <= END_DATE.isoformat()
    # SQLite-specific: strftime('%w') gives day of week, 0 = Sunday, 6 = Saturday.
    assert scalar(conn, """
        SELECT COUNT(*) FROM appointments
        WHERE strftime('%w', scheduled_at) IN ('0', '6')""") == 0


def test_patient_created_before_first_booking(conn):
    assert scalar(conn, """
        SELECT COUNT(*) FROM patients p
        JOIN (SELECT patient_id, MIN(booked_at) AS first_booked
              FROM appointments GROUP BY patient_id) f ON f.patient_id = p.patient_id
        WHERE p.created_date > substr(f.first_booked, 1, 10)""") == 0


# ------------------------------------------------------------------ patterns
def test_monday_no_shows_higher(conn):
    # SQLite-specific: strftime('%w') = '1' is Monday.
    rates = dict(conn.execute(f"""
        SELECT strftime('%w', scheduled_at) = '1' AS is_monday, {NO_SHOW_RATE}
        FROM appointments WHERE status <> 'Cancelled'
        GROUP BY is_monday""").fetchall())
    assert rates[1] - rates[0] >= 0.03


def _no_show_by_lead(conn):
    # SQLite-specific: julianday() for date differences (Postgres: date - date).
    rows = conn.execute(f"""
        SELECT CASE WHEN lead <= 7 THEN '0-7' WHEN lead <= 30 THEN '8-30' ELSE '31+' END AS bucket,
               {NO_SHOW_RATE}
        FROM (SELECT status,
                     julianday(date(scheduled_at)) - julianday(date(booked_at)) AS lead
              FROM appointments WHERE status <> 'Cancelled')
        GROUP BY bucket""").fetchall()
    return dict(rows)


def test_long_lead_time_no_shows_higher(conn):
    rates = _no_show_by_lead(conn)
    assert rates["31+"] - rates["0-7"] >= 0.05
    assert rates["0-7"] < rates["8-30"] < rates["31+"]


def test_weak_clinic_has_highest_no_show_rate(conn):
    rates = dict(conn.execute(f"""
        SELECT clinic_id, {NO_SHOW_RATE} FROM appointments
        WHERE status <> 'Cancelled' GROUP BY clinic_id""").fetchall())
    weak = rates.pop(WEAK_CLINIC_ID)
    assert weak - max(rates.values()) >= 0.03


def test_high_denial_payer_stands_out(conn):
    rates = dict(conn.execute("""
        SELECT payer_id, AVG(CASE WHEN status = 'Denied' THEN 1.0 ELSE 0.0 END)
        FROM claims GROUP BY payer_id""").fetchall())
    worst = rates.pop(HIGH_DENIAL_PAYER_ID)
    assert worst >= 1.5 * max(rates.values())


def test_winter_flu_bump(conn):
    # Average completed visits per month, Dec-Feb vs Jun-Aug.
    winter, summer = conn.execute("""
        SELECT AVG(CASE WHEN m IN ('12', '01', '02') THEN n END),
               AVG(CASE WHEN m IN ('06', '07', '08') THEN n END)
        FROM (SELECT substr(scheduled_at, 1, 7) AS ym, substr(scheduled_at, 6, 2) AS m,
                     COUNT(*) AS n
              FROM appointments WHERE status = 'Completed' GROUP BY ym, m)""").fetchone()
    assert winter >= 1.15 * summer


def test_winter_has_more_sick_visits(conn):
    rates = dict(conn.execute("""
        SELECT CASE WHEN substr(scheduled_at, 6, 2) IN ('12', '01', '02')
                    THEN 'winter' ELSE 'other' END AS season,
               AVG(CASE WHEN visit_type = 'Sick Visit' THEN 1.0 ELSE 0.0 END)
        FROM appointments GROUP BY season""").fetchall())
    assert rates["winter"] - rates["other"] >= 0.05


# --------------------------------------------------------------- determinism
def test_generation_is_deterministic():
    assert generate(42) == generate(42)
