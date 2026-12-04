"""Schema tests: build an empty DB from db/schema.sql and check its structure."""
import sqlite3
from pathlib import Path

import pytest

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "db" / "schema.sql"

EXPECTED_TABLES = {"clinics", "providers", "patients", "payers", "appointments", "claims"}

# table -> set of (child column, parent table, parent column)
EXPECTED_FKS = {
    "clinics": set(),
    "payers": set(),
    "providers": {("clinic_id", "clinics", "clinic_id")},
    "patients": {("primary_payer_id", "payers", "payer_id")},
    "appointments": {
        ("patient_id", "patients", "patient_id"),
        ("provider_id", "providers", "provider_id"),
        ("clinic_id", "clinics", "clinic_id"),
    },
    "claims": {
        ("appointment_id", "appointments", "appointment_id"),
        ("payer_id", "payers", "payer_id"),
    },
}

EXPECTED_INDEXES = {
    "idx_appt_clinic_sched",
    "idx_appt_sched",
    "idx_appt_provider_sched",
    "idx_claims_payer_status",
    "idx_claims_status_submitted",
    "idx_claims_paid_date",
}


@pytest.fixture
def conn():
    con = sqlite3.connect(":memory:")
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    yield con
    con.close()


def _names(conn, kind):
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = ? AND name NOT LIKE 'sqlite_%'",
        (kind,),
    )
    return {r[0] for r in rows}


def test_all_tables_exist(conn):
    assert _names(conn, "table") == EXPECTED_TABLES


@pytest.mark.parametrize("table", sorted(EXPECTED_FKS))
def test_foreign_keys(conn, table):
    # PRAGMA foreign_key_list columns: id, seq, table, from, to, ...
    fks = {(r[3], r[2], r[4]) for r in conn.execute(f"PRAGMA foreign_key_list({table})")}
    assert fks == EXPECTED_FKS[table]


def test_report_indexes_exist(conn):
    assert _names(conn, "index") == EXPECTED_INDEXES


def test_fk_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO providers (clinic_id, name, specialty, hire_date, weekly_slot_capacity) "
            "VALUES (999, 'Dr. Nobody', 'Family Medicine', '2020-01-01', 40)"
        )


def test_check_rejects_bad_status(conn):
    conn.execute("INSERT INTO payers (payer_id, name, type) VALUES (1, 'Acme', 'Commercial')")
    conn.execute("INSERT INTO clinics (clinic_id, name, city, opened_date) "
                 "VALUES (1, 'Katy', 'Katy', '2015-01-01')")
    conn.execute("INSERT INTO providers (provider_id, clinic_id, name, specialty, hire_date, "
                 "weekly_slot_capacity) VALUES (1, 1, 'Dr. A', 'Family Medicine', '2020-01-01', 40)")
    conn.execute("INSERT INTO patients (patient_id, birth_year, gender, zip_code, "
                 "primary_payer_id, created_date) VALUES (1, 1980, 'Female', '77494', 1, '2023-01-01')")
    insert_appt = (
        "INSERT INTO appointments (patient_id, provider_id, clinic_id, booked_at, scheduled_at, "
        "status, visit_type) VALUES (1, 1, 1, '2024-01-01 09:00:00', '2024-01-08 09:00:00', ?, 'Follow-up')"
    )
    conn.execute(insert_appt, ("Completed",))  # valid row is accepted
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert_appt, ("Late",))
