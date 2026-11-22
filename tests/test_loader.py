"""Test integrasi loader: satu laga dimuat dua kali tidak menggandakan baris.

Butuh koneksi database dan internet (mengunduh event laga final Piala Dunia
2022). Kalau salah satunya tidak tersedia, test dilewati dengan alasan jelas.
"""

from __future__ import annotations

import pytest

from src.config import get_connection
from src.ingest.statsbomb_loader import fetch_matches, load_match

MATCH_ID = 3869685  # Argentina vs France, final Piala Dunia 2022


def _match() -> dict:
    try:
        matches = fetch_matches(43, 106)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"tidak bisa mengunduh daftar laga: {exc}")
    selected = [m for m in matches if m["match_id"] == MATCH_ID]
    if not selected:
        pytest.skip(f"match {MATCH_ID} tidak ada di open data")
    return selected[0]


def _counts() -> tuple[int, int, int]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM events WHERE match_id = %s", (MATCH_ID,))
            events = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM shots WHERE match_id = %s", (MATCH_ID,))
            shots = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM passes WHERE match_id = %s", (MATCH_ID,))
            passes = cur.fetchone()[0]
        return events, shots, passes
    finally:
        conn.close()


def test_dua_kali_muat_tidak_menduplikasi():
    match = _match()

    first = load_match(match)
    after_first = _counts()
    second = load_match(match)
    after_second = _counts()

    assert first == second
    assert after_first == after_second
    assert after_first[0] > 0


def test_lineups_punya_menit_bermain():
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) FILTER (WHERE minutes IS NULL),
                       COUNT(*) FILTER (WHERE minutes > 130)
                FROM lineups
                WHERE match_id = %s
                """,
                (MATCH_ID,),
            )
            missing, too_long = cur.fetchone()
        assert missing == 0
        assert too_long == 0
    finally:
        conn.close()
