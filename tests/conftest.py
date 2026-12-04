"""Shared fixtures: build the seeded database once per test session."""
import sqlite3

import pytest

from scripts.build_db import build


@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("reports_db") / "clinic.db"
    build(path)
    return path


@pytest.fixture(scope="session")
def raw(db_path):
    """A plain connection for independent hand-written cross-check queries."""
    con = sqlite3.connect(db_path)
    yield con
    con.close()
