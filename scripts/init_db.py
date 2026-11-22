"""Buat tabel dan view P1. Idempoten: aman dijalankan berulang.

Pemakaian (dari root project):
    python scripts/init_db.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlparse

import psycopg2

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import database_url, get_connection  # noqa: E402

SQL_FILES = ("sql/01_schema.sql", "sql/02_views.sql")


def ensure_database() -> str:
    """Buat database dari DATABASE_URL kalau belum ada (idempoten)."""
    url = database_url()
    parsed = urlparse(url)
    database = parsed.path.lstrip("/")
    if not database:
        raise SystemExit("DATABASE_URL tidak memuat nama database")

    admin_url = url.replace(f"/{database}", "/postgres", 1)
    conn = psycopg2.connect(admin_url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
            if cur.fetchone() is None:
                cur.execute(f'CREATE DATABASE "{database}"')
                print(f"database '{database}' dibuat")
            else:
                print(f"database '{database}' sudah ada")
    finally:
        conn.close()
    return database


def main() -> None:
    ensure_database()
    conn = get_connection()
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            for relative in SQL_FILES:
                path = PROJECT_ROOT / relative
                print(f"menjalankan {relative} ...")
                cur.execute(path.read_text(encoding="utf-8"))

            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                ORDER BY 1
                """
            )
            tables = [row[0] for row in cur.fetchall()]
            print("tabel:", ", ".join(tables))

            for table in ("competitions", "teams", "players", "matches",
                          "lineups", "events", "shots", "passes"):
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                print(f"  {table:14s} {cur.fetchone()[0]:>7d} baris")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
