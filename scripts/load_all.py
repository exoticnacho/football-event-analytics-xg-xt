"""Muat banyak laga StatsBomb secara bertahap dan tahan gangguan jaringan.

Latih: La Liga 2020/2021 (11/90). Uji: FIFA World Cup 2022 (43/106).

Sifat:
- resume: laga yang sudah punya event di database dilewati
- retry 3x dengan jeda bertambah
- commit per laga, jadi kalau dihentikan progres tidak hilang

Contoh:
    python scripts/load_all.py --competition 43 --season 106
    python scripts/load_all.py --competition 11 --season 90 --limit 5
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import get_connection  # noqa: E402
from src.ingest.statsbomb_loader import fetch_matches, load_match  # noqa: E402


def already_loaded(match_id: int) -> bool:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM events WHERE match_id = %s",
                (match_id,),
            )
            return cur.fetchone()[0] > 0
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--competition", type=int, required=True)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--retries", type=int, default=3)
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:  # pragma: no cover
        pass

    matches = fetch_matches(args.competition, args.season)
    if args.limit:
        matches = matches[: args.limit]

    total = len(matches)
    loaded = skipped = failed = 0
    started = time.time()

    for i, match in enumerate(matches, start=1):
        match_id = match["match_id"]
        home = match["home_team"].get("home_team_name", "?")
        away = match["away_team"].get("away_team_name", "?")
        prefix = f"[{i}/{total}] {match_id} {home} vs {away}"

        if match.get("match_status") != "available":
            print(f"{prefix} -> dilewati (status {match.get('match_status')})", flush=True)
            skipped += 1
            continue

        if already_loaded(match_id):
            print(f"{prefix} -> sudah ada", flush=True)
            skipped += 1
            continue

        for attempt in range(1, args.retries + 1):
            try:
                counts = load_match(match)
                print(
                    f"{prefix} -> {counts['events']} event, "
                    f"{counts['shots']} tembakan, {counts['passes']} umpan",
                    flush=True,
                )
                loaded += 1
                break
            except Exception as exc:  # noqa: BLE001
                wait = 5 * attempt
                print(
                    f"{prefix} -> gagal ({type(exc).__name__}: {exc}), "
                    f"coba lagi dalam {wait}s",
                    flush=True,
                )
                if attempt == args.retries:
                    failed += 1
                else:
                    time.sleep(wait)

    elapsed = time.time() - started
    print(
        f"\nselesai: {loaded} dimuat, {skipped} dilewati, {failed} gagal, "
        f"{elapsed/60:.1f} menit",
        flush=True,
    )


if __name__ == "__main__":
    main()
