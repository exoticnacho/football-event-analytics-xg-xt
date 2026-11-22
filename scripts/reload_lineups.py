"""Isi ulang tabel `lineups` agar kolom `minutes` terisi.

Dipakai sekali setelah kolom `minutes` ditambahkan ke skema. Tidak mengunduh
ulang events, hanya file lineups per laga.

    python scripts/reload_lineups.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import get_connection  # noqa: E402
from src.ingest.statsbomb_loader import fetch_lineups, load_lineups  # noqa: E402


def match_end_minutes() -> dict[int, int]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT match_id, COALESCE(MAX(minute), 90)
                FROM events
                WHERE COALESCE(period, 1) <= 4
                GROUP BY match_id
                """
            )
            return {match_id: minute for match_id, minute in cur.fetchall()}
    finally:
        conn.close()


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:  # pragma: no cover
        pass

    ends = match_end_minutes()
    print(f"{len(ends)} laga akan diperbarui")

    conn = get_connection()
    updated = 0
    try:
        with conn.cursor() as cur:
            for match_id, end_minute in ends.items():
                try:
                    lineups = fetch_lineups(match_id)
                except Exception as exc:  # noqa: BLE001
                    print(f"  {match_id}: gagal ambil lineups ({exc})")
                    continue
                load_lineups(cur, match_id, lineups, end_minute)
                updated += 1
                if updated % 20 == 0:
                    print(f"  {updated}/{len(ends)} laga")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    print(f"selesai: {updated} laga")

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*), MIN(minutes), MAX(minutes) FROM lineups")
            print("lineups | min | max =", cur.fetchone())
    finally:
        conn.close()


if __name__ == "__main__":
    main()
