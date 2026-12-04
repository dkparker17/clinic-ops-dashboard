"""Load the report .sql files and run them into pandas DataFrames.

Every report takes the same three named parameters:
    :clinic_id   int, or None for all clinics
    :start_date  'YYYY-MM-DD' (inclusive)
    :end_date    'YYYY-MM-DD' (inclusive)
"""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd

from scripts.generate_data import END_DATE, START_DATE

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "clinic.db"
REPORTS_DIR = ROOT / "reports"


def list_reports() -> list[str]:
    """Report names (file stems), in order: ['01_no_show_rate', ...]."""
    return sorted(p.stem for p in REPORTS_DIR.glob("*.sql"))


def load_sql(name: str) -> str:
    """Return the SQL text of a report, by name with or without '.sql'."""
    path = REPORTS_DIR / (name if name.endswith(".sql") else f"{name}.sql")
    if not path.is_file():
        raise FileNotFoundError(f"No report {name!r}. Available: {', '.join(list_reports())}")
    return path.read_text(encoding="utf-8")


def _iso(d: date | str) -> str:
    return d.isoformat() if isinstance(d, date) else str(d)


def run_report(name: str,
               clinic_id: int | None = None,
               start_date: date | str = START_DATE,
               end_date: date | str = END_DATE,
               db_path: Path | str = DB_PATH) -> pd.DataFrame:
    """Run one report with its parameters and return the result as a DataFrame."""
    params = {
        "clinic_id": None if clinic_id is None else int(clinic_id),
        "start_date": _iso(start_date),
        "end_date": _iso(end_date),
    }
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys = ON")  # SQLite-specific: off by default
        return pd.read_sql_query(load_sql(name), con, params=params)
    finally:
        con.close()


def list_clinics(db_path: Path | str = DB_PATH) -> pd.DataFrame:
    """Clinic ids and names (for filters), from reports/lookups/clinics.sql."""
    sql = (REPORTS_DIR / "lookups" / "clinics.sql").read_text(encoding="utf-8")
    con = sqlite3.connect(db_path)
    try:
        return pd.read_sql_query(sql, con)
    finally:
        con.close()
