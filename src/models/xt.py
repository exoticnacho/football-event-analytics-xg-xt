"""Model Expected Threat (xT) berbasis grid 16 x 12.

Ide: nilai sebuah posisi = peluang posisi itu berujung gol dalam beberapa aksi
ke depan. Nilai dihitung dari matriks transisi antar-zona, bukan angka hardcode.

Grid 16 x 12 dipilih karena:
- 12 x 8 terlalu kasar untuk membedakan tepi kotak penalti dan tengah kotak
- 16 x 12 memberi sel sekitar 7.5 x 6.7 meter, masih cukup sampel per sel
  (~2.000 aksi per sel pada data ini)

Aksi yang dihitung: Pass, Carry, Dribble. Tembakan menjadi reward langsung
sebesar xG tembakan tersebut. Penalti dikeluarkan dari reward karena nilainya
0.78 dan akan menciptakan lonjakan palsu di titik penalti.

Jalankan:
    python -m src.models.xt
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from psycopg2.extras import execute_values

from src.config import PROJECT_ROOT, get_connection, get_engine

X_BINS = 16
Y_BINS = 12
PITCH_X = 120.0
PITCH_Y = 80.0
MAX_ITER = 2000
TOL = 1e-9
MOVE_TYPES = ("Pass", "Carry", "Dribble")

REPORTS = PROJECT_ROOT / "reports"


def cell_index(x: pd.Series, y: pd.Series) -> pd.Series:
    xi = np.clip((x / PITCH_X * X_BINS).astype(int), 0, X_BINS - 1)
    yi = np.clip((y / PITCH_Y * Y_BINS).astype(int), 0, Y_BINS - 1)
    return xi * Y_BINS + yi


def load_actions() -> pd.DataFrame:
    """Ambil aksi yang punya lokasi, urut sesuai urutan event."""
    query = """
        SELECT
            e.match_id,
            e.possession,
            e.team_id,
            e.index_in_match,
            e.event_type,
            e.player_id,
            e.location_x,
            e.location_y,
            e.shot_statsbomb_xg,
            e.raw #>> '{shot,type,name}' AS shot_type
        FROM events e
        WHERE e.location_x IS NOT NULL
          AND e.location_y IS NOT NULL
          AND e.team_id IS NOT NULL
          AND e.possession IS NOT NULL
          AND COALESCE(e.period, 1) <= 4
        ORDER BY e.match_id, e.index_in_match
    """
    engine = get_engine()
    try:
        frame = pd.read_sql_query(query, engine)
    finally:
        engine.dispose()
    return frame


def next_event_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Tempel lokasi event berikutnya dalam possession yang sama."""
    group = frame.groupby(["match_id", "possession"], sort=False)
    out = frame.copy()
    out["next_team_id"] = group["team_id"].shift(-1)
    out["next_x"] = group["location_x"].shift(-1)
    out["next_y"] = group["location_y"].shift(-1)
    return out


def build_transition(
    frame: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    """Kembalikan matriks transisi T, reward per sel, dan frame berlabel sel."""
    frame = frame.copy()
    frame["cell"] = cell_index(frame["location_x"], frame["location_y"])
    frame = next_event_columns(frame)

    is_shot = frame["event_type"] == "Shot"
    is_penalty = frame["shot_type"].eq("Penalty")
    is_move = frame["event_type"].isin(MOVE_TYPES)

    same_team = frame["next_team_id"] == frame["team_id"]
    has_next = frame["next_x"].notna()
    frame["next_cell"] = np.where(
        same_team & has_next,
        cell_index(frame["next_x"].fillna(0), frame["next_y"].fillna(0)),
        -1,
    )

    n_cells = X_BINS * Y_BINS
    counts = np.zeros((n_cells, n_cells))
    reward = np.zeros(n_cells)
    actions_per_cell = np.zeros(n_cells)

    # Aksi yang dihitung sebagai "keputusan": umpan, carry, dribble, tembakan.
    considered = frame[is_move | is_shot]
    for cell, next_cell, shot_xg, penalty, shot in zip(
        considered["cell"],
        considered["next_cell"],
        considered["shot_statsbomb_xg"],
        considered["shot_type"].eq("Penalty"),
        considered["event_type"].eq("Shot"),
    ):
        actions_per_cell[cell] += 1
        if shot_xg is not None and not pd.isna(shot_xg) and not penalty:
            reward[cell] += float(shot_xg)
        # Tembakan adalah terminal: nilainya sudah masuk sebagai reward.
        if not shot and next_cell >= 0 and next_cell != cell:
            counts[cell, next_cell] += 1

    denominator = np.where(actions_per_cell > 0, actions_per_cell, 1)
    transition = counts / denominator[:, None]
    reward = reward / denominator
    return transition, reward, frame


def solve_xt(transition: np.ndarray, reward: np.ndarray) -> np.ndarray:
    """Value iteration: V = reward + T V, sampai konvergen."""
    value = np.zeros(X_BINS * Y_BINS)
    for _ in range(MAX_ITER):
        updated = reward + transition.dot(value)
        if np.max(np.abs(updated - value)) < TOL:
            return updated
        value = updated
    raise RuntimeError("value iteration tidak konvergen")


def grid_frame(value: np.ndarray) -> pd.DataFrame:
    rows = [
        {
            "x_zone": cell // Y_BINS,
            "y_zone": cell % Y_BINS,
            "xt": float(value[cell]),
        }
        for cell in range(X_BINS * Y_BINS)
    ]
    return pd.DataFrame(rows)


def save_to_db(grid: pd.DataFrame, passes: pd.DataFrame) -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS xt_grid (
                    x_zone INTEGER NOT NULL,
                    y_zone INTEGER NOT NULL,
                    xt     DOUBLE PRECISION NOT NULL,
                    PRIMARY KEY (x_zone, y_zone)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS pass_xt (
                    event_uuid TEXT PRIMARY KEY
                        REFERENCES events(event_uuid) ON DELETE CASCADE,
                    match_id   INTEGER NOT NULL,
                    team_id    INTEGER,
                    player_id  INTEGER,
                    xt_start   DOUBLE PRECISION,
                    xt_end     DOUBLE PRECISION,
                    xt_gain    DOUBLE PRECISION
                )
                """
            )
            cur.execute("DELETE FROM xt_grid")
            cur.executemany(
                "INSERT INTO xt_grid (x_zone, y_zone, xt) VALUES (%s,%s,%s)",
                grid[["x_zone", "y_zone", "xt"]].itertuples(index=False, name=None),
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_pass_xt_match ON pass_xt(match_id)"
            )
            cur.execute("DELETE FROM pass_xt")
            execute_values(
                cur,
                """
                INSERT INTO pass_xt
                    (event_uuid, match_id, team_id, player_id,
                     xt_start, xt_end, xt_gain)
                VALUES %s
                """,
                passes[
                    [
                        "event_uuid",
                        "match_id",
                        "team_id",
                        "player_id",
                        "xt_start",
                        "xt_end",
                        "xt_gain",
                    ]
                ].itertuples(index=False, name=None),
                page_size=2000,
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def annotate_passes(value: np.ndarray) -> pd.DataFrame:
    """Hitung xT awal, akhir, dan tambahan untuk setiap umpan sukses."""
    query = """
        SELECT
            p.event_uuid,
            p.match_id,
            p.team_id,
            p.player_id,
            pl.player_name,
            p.location_x,
            p.location_y,
            p.end_location_x,
            p.end_location_y
        FROM passes p
        LEFT JOIN players pl ON pl.player_id = p.player_id
        WHERE p.outcome IS NULL
          AND p.end_location_x IS NOT NULL
          AND p.end_location_y IS NOT NULL
    """
    engine = get_engine()
    try:
        passes = pd.read_sql_query(query, engine)
    finally:
        engine.dispose()

    passes["cell_start"] = cell_index(passes["location_x"], passes["location_y"])
    passes["cell_end"] = cell_index(passes["end_location_x"], passes["end_location_y"])
    passes["xt_start"] = value[passes["cell_start"]]
    passes["xt_end"] = value[passes["cell_end"]]
    passes["xt_gain"] = passes["xt_end"] - passes["xt_start"]
    return passes


def print_sanity(grid: pd.DataFrame) -> None:
    """Tampilkan grid sebagai heatmap teks: baris y, kolom x."""
    pivot = grid.pivot(index="y_zone", columns="x_zone", values="xt").sort_index(
        ascending=False
    )
    print("\n== nilai xT per zona (baris = y, kolom = x; x=15 dekat gawang) ==")
    print(pivot.round(4).to_string())
    hottest = grid.nlargest(3, "xt")
    print("\n3 zona dengan xT tertinggi:")
    for row in hottest.itertuples(index=False):
        print(f"  x={row.x_zone:2d}, y={row.y_zone:2d} -> {row.xt:.4f}")


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:  # pragma: no cover
        pass

    engine = get_engine()
    try:
        total = pd.read_sql_query("SELECT COUNT(*) AS n FROM events", engine)
    finally:
        engine.dispose()
    print(f"event tersedia: {int(total['n'].iloc[0])}")

    actions = load_actions()
    print(f"aksi berposisi: {len(actions)}")

    transition, reward, labeled = build_transition(actions)
    print(
        f"transisi terisi: {int((transition > 0).sum())} sel, "
        f"reward bukan nol: {int((reward > 0).sum())} sel"
    )

    value = solve_xt(transition, reward)
    grid = grid_frame(value)

    REPORTS.mkdir(exist_ok=True)
    grid.to_csv(REPORTS / "xt_grid.csv", index=False)
    print_sanity(grid)

    passes = annotate_passes(value)
    save_to_db(grid, passes)
    print(f"\npass_xt: {len(passes)} umpan sukses tersimpan")

    # Contoh top-10 umpan per satu laga final Piala Dunia 2022.
    match_id = 3869685
    top = passes[passes["match_id"] == match_id].nlargest(10, "xt_gain")
    print(f"\n== top-10 umpan dengan xT tambahan tertinggi (match {match_id}) ==")
    print(
        top[
            [
                "player_name",
                "location_x",
                "location_y",
                "xt_start",
                "xt_end",
                "xt_gain",
            ]
        ]
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()
