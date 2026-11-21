"""Demo query vertical slice: 1 laga -> beberapa baris -> 1 query.

Jalankan dari root project:
    python scripts/demo_query.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import get_connection  # noqa: E402

MATCH_ID = 3869685  # Argentina vs France, Final Piala Dunia 2022


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:  # pragma: no cover
        pass

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT home_team, away_team, home_score, away_score, shots, total_xg
                FROM v_match_summary
                WHERE match_id = %s
                """,
                (MATCH_ID,),
            )
            summary = cur.fetchone()
            if not summary:
                raise SystemExit(f"match {MATCH_ID} belum dimuat")
            home, away, hs, as_, shots, xg = summary
            print(f"{home} {hs}-{as_} {away} | {shots} tembakan | xG {xg}")

            cur.execute(
                """
                SELECT COALESCE(p.player_name, '?') AS pemain,
                       s.minute,
                       ROUND(s.statsbomb_xg::numeric, 3) AS xg,
                       s.outcome
                FROM shots s
                LEFT JOIN players p ON p.player_id = s.player_id
                WHERE s.match_id = %s
                  AND COALESCE(s.period, 1) <= 4
                ORDER BY s.statsbomb_xg DESC
                LIMIT 5
                """,
                (MATCH_ID,),
            )
            print("\n5 tembakan dengan xG tertinggi:")
            print(f"  {'pemain':28s} {'menit':>5s} {'xG':>6s}  hasil")
            for name, minute, xg_value, outcome in cur.fetchall():
                print(f"  {name:28s} {minute:>5d} {float(xg_value):>6.3f}  {outcome}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
