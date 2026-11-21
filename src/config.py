"""Konfigurasi project: .env + koneksi database."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL belum diisi di .env")
    return url


def get_connection():
    """Koneksi psycopg2 baru (autocommit dimatikan, commit manual)."""
    return psycopg2.connect(database_url())
