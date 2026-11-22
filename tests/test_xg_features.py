"""Test fitur xG: geometri, label, dan penanganan nilai hilang."""

from __future__ import annotations

import math

import pandas as pd

from src.features.xg_features import (
    build_shot_features,
    distance_to_goal,
    goal_angle,
    shot_zone,
)


def test_jarak_titik_penalti():
    # Titik penalti StatsBomb: (108, 40), gawang di (120, 40) -> 12 yard.
    assert distance_to_goal(108, 40) == 12


def test_sudut_titik_penalti():
    # lebar gawang 8 yard, jarak 12 yard -> 2 * atan(4/12)
    expected = math.degrees(2 * math.atan(4 / 12))
    assert goal_angle(108, 40) == expected


def test_sudut_mengecil_saat_menjauh():
    dekat = goal_angle(110, 40)
    jauh = goal_angle(80, 40)
    assert dekat > jauh


def test_zona_di_clip_di_batas_lapangan():
    # x=120 dan y=80 adalah batas; tidak boleh menghasilkan indeks 6 atau 4.
    zone = shot_zone(pd.Series([120.0]), pd.Series([80.0]))
    assert zone.iloc[0] == "5-3"


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "location_x": [108.0, 90.0, None],
            "location_y": [40.0, 30.0, None],
            "outcome": ["Goal", "Saved", "Off T"],
            "body_part": ["Right Foot", None, "Left Foot"],
            "technique": ["Normal", "Normal", None],
            "play_pattern": ["Regular Play", None, "From Corner"],
            "first_time": [False, None, True],
            "under_pressure": [False, True, None],
            "raw": [
                {"shot": {"type": {"name": "Penalty"}, "one_on_one": True}},
                {"shot": {"type": {"name": "Open Play"}}},
                {},
            ],
        }
    )


def test_label_dan_flag_dari_raw():
    out = build_shot_features(_frame())
    assert out["is_goal"].tolist() == [1, 0, 0]
    assert out["is_penalty"].tolist() == [True, False, False]
    assert out["one_on_one"].tolist() == [True, False, False]


def test_nilai_hilang_tidak_melempar_error():
    out = build_shot_features(_frame())
    assert out["body_part"].isna().sum() == 0
    assert out["play_pattern"].isna().sum() == 0
    assert out["first_time"].dtype == bool
    assert out["under_pressure"].dtype == bool


def test_jarak_dan_sudut_masih_dihitung_untuk_lokasi_hilang():
    out = build_shot_features(_frame())
    # Baris tanpa lokasi menghasilkan NaN, bukan crash.
    assert out["distance"].isna().iloc[-1]
