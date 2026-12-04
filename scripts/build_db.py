"""Drop and rebuild data/clinic.db from db/schema.sql and the data generator.

Run from the project root:  python -m scripts.build_db
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from scripts.generate_data import COLUMNS, SEED, generate

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "clinic.db"
SCHEMA_PATH = ROOT / "db" / "schema.sql"


def build(db_path: Path = DB_PATH, seed: int = SEED) -> dict[str, int]:
    """Create a fresh database at db_path and return row counts per table."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    data = generate(seed)
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys = ON")  # SQLite-specific: off by default
        con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        with con:  # one transaction for all inserts
            for table, cols in COLUMNS.items():  # parent-first order
                sql = (f"INSERT INTO {table} ({', '.join(cols)}) "
                       f"VALUES ({', '.join('?' * len(cols))})")
                con.executemany(sql, data[table])
        problems = con.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise RuntimeError(f"Foreign key violations: {problems[:5]}")
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in COLUMNS}
    finally:
        con.close()


def main() -> None:
    start = time.perf_counter()
    counts = build()
    elapsed = time.perf_counter() - start
    print(f"Built {DB_PATH.relative_to(ROOT)} in {elapsed:.1f}s")
    for table, n in counts.items():
        print(f"  {table:<13} {n:>7,}")


if __name__ == "__main__":
    main()
