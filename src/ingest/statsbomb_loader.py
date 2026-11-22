"""Loader StatsBomb open data -> PostgreSQL.

Dipakai oleh `scripts/init_db.py` dan bisa dijalankan langsung:

    python -m src.ingest.statsbomb_loader --competition 43 --season 106 --limit 1

Sumber data: https://github.com/statsbomb/open-data (non-komersial, wajib atribusi).
"""

from __future__ import annotations

import argparse
from typing import Any

import requests
from psycopg2.extras import Json, execute_values

from src.config import get_connection

BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
TIMEOUT = 60


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def fetch_json(url: str) -> Any:
    response = requests.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def fetch_matches(competition_id: int, season_id: int) -> list[dict]:
    return fetch_json(f"{BASE}/matches/{competition_id}/{season_id}.json")


def fetch_events(match_id: int) -> list[dict]:
    return fetch_json(f"{BASE}/events/{match_id}.json")


def fetch_lineups(match_id: int) -> list[dict]:
    return fetch_json(f"{BASE}/lineups/{match_id}.json")


# --------------------------------------------------------------------------- #
# Upsert helpers
# --------------------------------------------------------------------------- #
def upsert_competitions(cur, matches: list[dict]) -> None:
    rows = {
        (
            m["competition"]["competition_id"],
            m["season"]["season_id"],
            m["competition"]["competition_name"],
            m["season"]["season_name"],
        )
        for m in matches
    }
    execute_values(
        cur,
        """
        INSERT INTO competitions
            (competition_id, season_id, competition_name, season_name)
        VALUES %s
        ON CONFLICT (competition_id, season_id) DO UPDATE
            SET competition_name = EXCLUDED.competition_name,
                season_name      = EXCLUDED.season_name
        """,
        list(rows),
    )


def upsert_team(cur, team_id: int | None, team_name: str | None) -> None:
    if team_id is None or team_name is None:
        return
    cur.execute(
        """
        INSERT INTO teams (team_id, team_name) VALUES (%s, %s)
        ON CONFLICT (team_id) DO UPDATE SET team_name = EXCLUDED.team_name
        """,
        (team_id, team_name),
    )


def upsert_players_from_events(cur, events: list[dict]) -> None:
    rows = {
        (e["player"]["id"], e["player"]["name"])
        for e in events
        if e.get("player")
    }
    if not rows:
        return
    execute_values(
        cur,
        """
        INSERT INTO players (player_id, player_name) VALUES %s
        ON CONFLICT (player_id) DO UPDATE SET player_name = EXCLUDED.player_name
        """,
        list(rows),
    )


def upsert_match(cur, match: dict) -> None:
    home = match["home_team"]
    away = match["away_team"]
    cur.execute(
        """
        INSERT INTO matches (
            match_id, competition_id, season_id, match_date, kick_off,
            home_team_id, away_team_id, home_score, away_score, stadium, referee
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (match_id) DO UPDATE SET
            competition_id = EXCLUDED.competition_id,
            season_id      = EXCLUDED.season_id,
            match_date     = EXCLUDED.match_date,
            kick_off       = EXCLUDED.kick_off,
            home_team_id   = EXCLUDED.home_team_id,
            away_team_id   = EXCLUDED.away_team_id,
            home_score     = EXCLUDED.home_score,
            away_score     = EXCLUDED.away_score,
            stadium        = EXCLUDED.stadium,
            referee        = EXCLUDED.referee
        """,
        (
            match["match_id"],
            match["competition"]["competition_id"],
            match["season"]["season_id"],
            match.get("match_date"),
            match.get("kick_off"),
            home["home_team_id"],
            away["away_team_id"],
            match.get("home_score"),
            match.get("away_score"),
            (match.get("stadium") or {}).get("name"),
            (match.get("referee") or {}).get("name"),
        ),
    )


def _clock_to_seconds(clock: str | None) -> int | None:
    if not clock:
        return None
    minute, second = clock.split(":")
    return int(minute) * 60 + int(second)


def minutes_played(positions: list[dict], match_end_minute: int) -> int:
    """Menit bermain dari spell posisi.

    Memakai waktu masuk spell pertama dan waktu keluar spell terakhir.
    Penjumlahan durasi per spell tidak dipakai karena pada laga perpanjangan
    waktu sebagian `to` memakai jam per periode (mis. "28:11"), sehingga
    penjumlahan bisa menghasilkan > 120 menit.
    """
    if not positions:
        return 0

    first = _clock_to_seconds(positions[0].get("from")) or 0
    last = _clock_to_seconds(positions[-1].get("to"))
    if last is None or last < first:
        last = match_end_minute * 60

    return max(0, round((last - first) / 60))


def load_lineups(
    cur, match_id: int, lineups: list[dict], match_end_minute: int = 90
) -> int:
    count = 0
    for team in lineups:
        upsert_team(cur, team["team_id"], team["team_name"])
        for player in team.get("lineup", []):
            cur.execute(
                """
                INSERT INTO players (player_id, player_name) VALUES (%s, %s)
                ON CONFLICT (player_id) DO UPDATE SET player_name = EXCLUDED.player_name
                """,
                (player["player_id"], player["player_name"]),
            )
            positions = player.get("positions") or []
            position = positions[0].get("position") if positions else None
            cur.execute(
                """
                INSERT INTO lineups
                    (match_id, team_id, player_id, shirt_number, position, minutes)
                VALUES (%s,%s,%s,%s,%s,%s)
                ON CONFLICT (match_id, player_id) DO UPDATE
                    SET team_id = EXCLUDED.team_id,
                        shirt_number = EXCLUDED.shirt_number,
                        position = EXCLUDED.position,
                        minutes = EXCLUDED.minutes
                """,
                (
                    match_id,
                    team["team_id"],
                    player["player_id"],
                    player.get("jersey_number"),
                    position,
                    minutes_played(positions, match_end_minute),
                ),
            )
            count += 1
    return count


# --------------------------------------------------------------------------- #
# Events
# --------------------------------------------------------------------------- #
def _event_row(event: dict, match_id: int) -> tuple:
    location = event.get("location") or [None, None]
    pass_ = event.get("pass") or {}
    shot = event.get("shot") or {}
    end = pass_.get("end_location") or [None, None]

    return (
        event["id"],
        match_id,
        event.get("index"),
        event.get("period"),
        event.get("minute"),
        event.get("second"),
        (event.get("type") or {}).get("name"),
        event.get("possession"),
        (event.get("play_pattern") or {}).get("name"),
        (event.get("team") or {}).get("id"),
        (event.get("player") or {}).get("id"),
        location[0],
        location[1],
        end[0],
        end[1],
        event.get("duration"),
        event.get("under_pressure"),
        (shot.get("body_part") or {}).get("name"),
        (pass_.get("outcome") or {}).get("name"),
        (shot.get("outcome") or {}).get("name"),
        shot.get("statsbomb_xg"),
        Json(event),
    )


EVENT_COLUMNS = """
    event_uuid, match_id, index_in_match, period, minute, second,
    event_type, possession, play_pattern, team_id, player_id,
    location_x, location_y, end_location_x, end_location_y,
    duration, under_pressure, body_part, pass_outcome, shot_outcome,
    shot_statsbomb_xg, raw
"""


def load_events(cur, match_id: int, events: list[dict]) -> int:
    cur.execute("DELETE FROM events WHERE match_id = %s", (match_id,))
    rows = [_event_row(event, match_id) for event in events]
    if not rows:
        return 0
    execute_values(
        cur,
        f"INSERT INTO events ({EVENT_COLUMNS}) VALUES %s",
        rows,
        page_size=500,
    )
    return len(rows)


def load_shots(cur, match_id: int, events: list[dict]) -> int:
    rows = []
    for event in events:
        shot = event.get("shot")
        if not shot:
            continue
        location = event.get("location") or [None, None]
        rows.append(
            (
                event["id"],
                match_id,
                (event.get("team") or {}).get("id"),
                (event.get("player") or {}).get("id"),
                event.get("minute"),
                event.get("period"),
                location[0],
                location[1],
                shot.get("statsbomb_xg"),
                (shot.get("outcome") or {}).get("name"),
                (shot.get("body_part") or {}).get("name"),
                (shot.get("technique") or {}).get("name"),
                shot.get("first_time"),
                event.get("under_pressure"),
            )
        )
    if not rows:
        return 0
    execute_values(
        cur,
        """
        INSERT INTO shots (
            event_uuid, match_id, team_id, player_id, minute,
            period, location_x, location_y, statsbomb_xg, outcome, body_part,
            technique, first_time, under_pressure
        ) VALUES %s
        """,
        rows,
    )
    return len(rows)


def load_passes(cur, match_id: int, events: list[dict]) -> int:
    rows = []
    for event in events:
        pass_ = event.get("pass")
        if not pass_:
            continue
        location = event.get("location") or [None, None]
        end = pass_.get("end_location") or [None, None]
        rows.append(
            (
                event["id"],
                match_id,
                (event.get("team") or {}).get("id"),
                (event.get("player") or {}).get("id"),
                (pass_.get("recipient") or {}).get("id"),
                event.get("minute"),
                location[0],
                location[1],
                end[0],
                end[1],
                pass_.get("length"),
                pass_.get("angle"),
                (pass_.get("height") or {}).get("name"),
                (pass_.get("outcome") or {}).get("name"),
            )
        )
    if not rows:
        return 0
    execute_values(
        cur,
        """
        INSERT INTO passes (
            event_uuid, match_id, team_id, player_id, recipient_id, minute,
            location_x, location_y, end_location_x, end_location_y,
            pass_length, pass_angle, pass_height, outcome
        ) VALUES %s
        """,
        rows,
    )
    return len(rows)


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def load_match(match: dict) -> dict[str, int]:
    """Muat satu laga lengkap. Idempoten: event lama dihapus lebih dulu."""
    match_id = match["match_id"]
    events = fetch_events(match_id)
    lineups = fetch_lineups(match_id)

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            upsert_competitions(cur, [match])
            upsert_team(
                cur,
                match["home_team"]["home_team_id"],
                match["home_team"]["home_team_name"],
            )
            upsert_team(
                cur,
                match["away_team"]["away_team_id"],
                match["away_team"]["away_team_name"],
            )
            upsert_match(cur, match)
            upsert_players_from_events(cur, events)
            match_end_minute = max(
                (e.get("minute") or 0) for e in events if (e.get("period") or 0) <= 4
            )
            lineup_count = load_lineups(cur, match_id, lineups, match_end_minute)
            event_count = load_events(cur, match_id, events)
            shot_count = load_shots(cur, match_id, events)
            pass_count = load_passes(cur, match_id, events)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {
        "match_id": match_id,
        "lineups": lineup_count,
        "events": event_count,
        "shots": shot_count,
        "passes": pass_count,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Muat satu laga StatsBomb ke PostgreSQL")
    parser.add_argument("--competition", type=int, required=True)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--match-id", type=int, default=None)
    parser.add_argument("--limit", type=int, default=1, help="jumlah laga jika --match-id kosong")
    args = parser.parse_args()

    matches = fetch_matches(args.competition, args.season)
    print(f"{len(matches)} laga ditemukan untuk {args.competition}/{args.season}")

    if args.match_id:
        selected = [m for m in matches if m["match_id"] == args.match_id]
        if not selected:
            raise SystemExit(f"match_id {args.match_id} tidak ada di kompetisi ini")
    else:
        selected = matches[: args.limit]

    for match in selected:
        print(
            f"memuat {match['match_id']}: "
            f"{match['home_team']['home_team_name']} vs "
            f"{match['away_team']['away_team_name']} ({match.get('match_date')})"
        )
        counts = load_match(match)
        print("  ", counts)


if __name__ == "__main__":
    main()
