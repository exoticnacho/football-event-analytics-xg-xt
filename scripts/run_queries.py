"""Jalankan semua query di sql/queries/ dan tampilkan hasil ringkas.

    python scripts/run_queries.py
    python scripts/run_queries.py --limit 3 --rows 5
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import get_connection  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="batasi jumlah file")
    parser.add_argument("--rows", type=int, default=5, help="baris contoh per query")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:  # pragma: no cover
        pass

    files = sorted((PROJECT_ROOT / "sql" / "queries").glob("*.sql"))
    if args.limit:
        files = files[: args.limit]

    conn = get_connection()
    ok = failed = 0
    try:
        with conn.cursor() as cur:
            for path in files:
                sql = path.read_text(encoding="utf-8")
                started = time.time()
                try:
                    cur.execute(sql)
                    rows = cur.fetchall()
                    headers = [d[0] for d in cur.description]
                    elapsed = (time.time() - started) * 1000
                    print(f"\n=== {path.name} | {len(rows)} baris | {elapsed:.0f} ms ===")
                    print(" | ".join(headers))
                    for row in rows[: args.rows]:
                        print(" | ".join(str(value) for value in row))
                    ok += 1
                except Exception as exc:  # noqa: BLE001
                    conn.rollback()
                    print(f"\n=== {path.name} | GAGAL ===")
                    print(f"  {type(exc).__name__}: {exc}")
                    failed += 1
    finally:
        conn.close()

    print(f"\n{ok} query berhasil, {failed} gagal")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
