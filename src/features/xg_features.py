"""Rekayasa fitur xG dari tabel `shots` + `events`.

Fitur yang dipakai:
- jarak ke titik tengah gawang (120, 40)
- sudut gawang: lebar gawang yang terlihat dari posisi tembakan
- bagian tubuh, teknik, pola permainan
- tekanan, first-time shot, penalti, one-on-one, open goal, deflected, dribble

Catatan: penalti diberi flag `is_penalty`. Tanpa flag itu, model terpaksa
menebak situasi yang sebenarnya sudah diketahui sebelum tembakan diambil.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from src.config import get_engine

GOAL_X = 120.0
GOAL_Y = 40.0
POST_TOP = 44.0
POST_BOTTOM = 36.0

CATEGORICAL = ["body_part", "technique", "play_pattern"]
BOOLEAN = [
    "under_pressure",
    "first_time",
    "is_penalty",
    "one_on_one",
    "open_goal",
    "deflected",
    "follows_dribble",
]
NUMERIC = ["distance", "angle"]


def distance_to_goal(x: float, y: float) -> float:
    return math.hypot(GOAL_X - x, GOAL_Y - y)


def goal_angle(x: float, y: float) -> float:
    """Sudut (derajat) antara dua tiang gawang dilihat dari titik (x, y)."""
    dx = GOAL_X - x
    dy_top = POST_TOP - y
    dy_bottom = POST_BOTTOM - y
    angle = abs(math.atan2(dy_top, dx) - math.atan2(dy_bottom, dx))
    return math.degrees(angle)


def load_shots(competition_id: int | None = None) -> pd.DataFrame:
    """Ambil semua tembakan (period <= 4, adu penalti dikecualikan)."""
    query = """
        SELECT
            s.event_uuid,
            s.match_id,
            s.team_id,
            s.player_id,
            pl.player_name,
            s.minute,
            s.period,
            s.location_x,
            s.location_y,
            s.statsbomb_xg,
            s.outcome,
            s.body_part,
            s.technique,
            s.first_time,
            s.under_pressure,
            e.play_pattern,
            e.raw,
            m.match_date,
            m.competition_id
        FROM shots s
        JOIN events  e ON e.event_uuid = s.event_uuid
        JOIN matches m ON m.match_id = s.match_id
        LEFT JOIN players pl ON pl.player_id = s.player_id
        WHERE COALESCE(s.period, 1) <= 4
    """
    params: tuple[Any, ...] = ()
    if competition_id is not None:
        query += " AND m.competition_id = %s"
        params = (competition_id,)

    conn = get_engine()
    try:
        frame = pd.read_sql_query(query, conn, params=params)
    finally:
        conn.dispose()

    frame["match_date"] = pd.to_datetime(frame["match_date"])
    return frame


def _raw_flag(raw: dict, key: str) -> bool:
    shot = (raw or {}).get("shot") or {}
    return bool(shot.get(key, False))


def _shot_type(raw: dict) -> str:
    shot = (raw or {}).get("shot") or {}
    return ((shot.get("type") or {}).get("name")) or "Unknown"


def build_shot_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Ubah DataFrame mentah menjadi fitur + label `is_goal`."""
    out = frame.copy()

    x = out["location_x"].astype(float)
    y = out["location_y"].astype(float)
    valid = x.notna() & y.notna()
    out["distance"] = [
        distance_to_goal(a, b) if ok else float("nan")
        for a, b, ok in zip(x, y, valid)
    ]
    out["angle"] = [
        goal_angle(a, b) if ok else float("nan")
        for a, b, ok in zip(x, y, valid)
    ]

    out["is_goal"] = (out["outcome"] == "Goal").astype(int)
    out["is_penalty"] = out["raw"].map(_shot_type).eq("Penalty")
    out["one_on_one"] = out["raw"].map(lambda r: _raw_flag(r, "one_on_one"))
    out["open_goal"] = out["raw"].map(lambda r: _raw_flag(r, "open_goal"))
    out["deflected"] = out["raw"].map(lambda r: _raw_flag(r, "deflected"))
    out["follows_dribble"] = out["raw"].map(
        lambda r: _raw_flag(r, "follows_dribble")
    )

    for column in CATEGORICAL:
        out[column] = out[column].fillna("Unknown").astype(str)
    for column in BOOLEAN:
        out[column] = out[column].fillna(False).astype(bool)

    return out


def shot_zone(x: pd.Series, y: pd.Series, x_bins: int = 6, y_bins: int = 4) -> pd.Series:
    """Zona kasar lapangan untuk baseline frekuensi tembakan per zona."""
    xi = np.clip((x / GOAL_X * x_bins).astype(int), 0, x_bins - 1)
    yi = np.clip((y / 80.0 * y_bins).astype(int), 0, y_bins - 1)
    return xi.astype(str) + "-" + yi.astype(str)
