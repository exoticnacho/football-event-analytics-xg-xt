"""Dashboard P1: shot map + xG, umpan terbaik menurut xT, radar pemain.

Jalankan dari root project:
    streamlit run app/dashboard.py

Prasyarat: database sudah diisi dan model sudah dijalankan
(`python -m src.models.xg`, `python -m src.models.xt`, `python -m src.models.clustering`).
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import PROJECT_ROOT as CONFIG_ROOT, get_engine  # noqa: E402

REPORTS = CONFIG_ROOT / "reports"
PITCH_LENGTH = 120
PITCH_WIDTH = 80

st.set_page_config(page_title="Sports Analytics", layout="wide")


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
@st.cache_data(show_spinner=False)
def load_matches() -> pd.DataFrame:
    query = """
        SELECT
            m.match_id,
            m.match_date,
            c.competition_name,
            c.season_name,
            ht.team_name AS home_team,
            aw.team_name AS away_team,
            m.home_score,
            m.away_score
        FROM matches m
        JOIN competitions c ON c.competition_id = m.competition_id
                            AND c.season_id = m.season_id
        JOIN teams ht ON ht.team_id = m.home_team_id
        JOIN teams aw ON aw.team_id = m.away_team_id
        ORDER BY m.match_date DESC
    """
    engine = get_engine()
    try:
        return pd.read_sql_query(query, engine)
    finally:
        engine.dispose()


@st.cache_data(show_spinner=False)
def load_shots(match_id: int) -> pd.DataFrame:
    query = """
        SELECT
            s.event_uuid,
            pl.player_name,
            t.team_name,
            s.minute,
            s.location_x,
            s.location_y,
            s.statsbomb_xg,
            s.outcome
        FROM shots s
        LEFT JOIN players pl ON pl.player_id = s.player_id
        LEFT JOIN teams t    ON t.team_id = s.team_id
        WHERE s.match_id = %s
          AND COALESCE(s.period, 1) <= 4
    """
    engine = get_engine()
    try:
        return pd.read_sql_query(query, engine, params=(match_id,))
    finally:
        engine.dispose()


@st.cache_data(show_spinner=False)
def load_xt(match_id: int, limit: int = 10) -> pd.DataFrame:
    query = """
        SELECT
            pl.player_name,
            t.team_name,
            p.minute,
            px.xt_start,
            px.xt_end,
            px.xt_gain
        FROM pass_xt px
        JOIN passes p        ON p.event_uuid = px.event_uuid
        LEFT JOIN players pl ON pl.player_id = px.player_id
        LEFT JOIN teams t    ON t.team_id = px.team_id
        WHERE px.match_id = %s
        ORDER BY px.xt_gain DESC
        LIMIT %s
    """
    engine = get_engine()
    try:
        return pd.read_sql_query(query, engine, params=(match_id, limit))
    finally:
        engine.dispose()


@st.cache_data(show_spinner=False)
def load_clusters() -> pd.DataFrame:
    path = REPORTS / "clusters.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


# --------------------------------------------------------------------------- #
# Gambar
# --------------------------------------------------------------------------- #
def draw_pitch(ax) -> None:
    ax.set_xlim(-2, PITCH_LENGTH + 2)
    ax.set_ylim(-2, PITCH_WIDTH + 2)
    ax.set_facecolor("#0f6b3a")
    ax.plot([0, PITCH_LENGTH], [0, 0], color="white", lw=1)
    ax.plot([0, PITCH_LENGTH], [PITCH_WIDTH, PITCH_WIDTH], color="white", lw=1)
    ax.plot([0, 0], [0, PITCH_WIDTH], color="white", lw=1)
    ax.plot([PITCH_LENGTH, PITCH_LENGTH], [0, PITCH_WIDTH], color="white", lw=1)
    ax.plot([PITCH_LENGTH / 2] * 2, [0, PITCH_WIDTH], color="white", lw=1)
    circle = plt.Circle((PITCH_LENGTH / 2, PITCH_WIDTH / 2), 10, fill=False, color="white", lw=1)
    ax.add_patch(circle)
    ax.add_patch(plt.Rectangle((102, 18), 18, 44, fill=False, color="white", lw=1))
    ax.add_patch(plt.Rectangle((114, 30), 6, 20, fill=False, color="white", lw=1))
    ax.add_patch(plt.Rectangle((0, 18), 18, 44, fill=False, color="white", lw=1))
    ax.add_patch(plt.Rectangle((0, 30), 6, 20, fill=False, color="white", lw=1))
    ax.set_xticks([])
    ax.set_yticks([])


def shot_map(shots: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(10, 6.5))
    draw_pitch(ax)
    if shots.empty:
        ax.text(60, 40, "Tidak ada tembakan", ha="center", color="white")
        return fig

    goals = shots[shots["outcome"] == "Goal"]
    others = shots[shots["outcome"] != "Goal"]
    size = np.clip(shots["statsbomb_xg"].fillna(0.05) * 900, 25, 320)

    ax.scatter(
        others["location_x"], others["location_y"],
        s=size[others.index], color="#ffd166", edgecolor="black",
        alpha=0.8, label="bukan gol",
    )
    ax.scatter(
        goals["location_x"], goals["location_y"],
        s=size[goals.index], color="#ef476f", edgecolor="black",
        alpha=0.9, label="gol",
    )
    ax.legend(loc="upper left", fontsize=8)
    ax.set_title(f"Shot map — ukuran titik = xG (total {shots['statsbomb_xg'].sum():.2f})")
    fig.tight_layout()
    return fig


def radar(player_row: pd.Series, cluster_mean: pd.Series, player_name: str, cluster_name: str):
    labels = [
        "Tembakan", "Gol", "xG", "Umpan", "Umpan progresif",
        "Umpan 1/3 akhir", "Carry", "Tekanan", "Tekel", "Intersepsi", "Dribble",
    ]
    columns = [column for column in player_row.index if column.endswith("_p90")]
    angles = np.linspace(0, 2 * np.pi, len(columns), endpoint=False).tolist()
    angles += angles[:1]

    values = player_row[columns].to_numpy(dtype=float).tolist()
    values += values[:1]
    means = cluster_mean[columns].to_numpy(dtype=float).tolist()
    means += means[:1]

    fig, ax = plt.subplots(figsize=(5.5, 5.5), subplot_kw={"polar": True})
    ax.plot(angles, values, linewidth=2, label=player_name)
    ax.fill(angles, values, alpha=0.18)
    ax.plot(angles, means, linewidth=1, linestyle="--", label=f"rata-rata {cluster_name}")
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(labels, fontsize=7)
    ax.set_yticklabels([])
    ax.legend(loc="upper right", bbox_to_anchor=(1.25, 1.1), fontsize=8)
    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------- #
# Layout
# --------------------------------------------------------------------------- #
st.title("Sports Analytics — StatsBomb Open Data")
st.caption(
    "La Liga 2020/2021 + Piala Dunia 2022. Data: StatsBomb Open Data, "
    "lisensi non-komersial, wajib atribusi."
)

matches = load_matches()
if matches.empty:
    st.error("Database kosong. Jalankan scripts/load_all.py lebih dulu.")
    st.stop()

labels = matches.apply(
    lambda row: (
        f"{row.match_date} | {row.home_team} {row.home_score}-{row.away_score} "
        f"{row.away_team} ({row.competition_name})"
    ),
    axis=1,
)
selected_label = st.sidebar.selectbox("Pilih laga", labels)
selected = matches.loc[labels == selected_label].iloc[0]
match_id = int(selected["match_id"])

tab_shot, tab_xt, tab_radar = st.tabs(["Shot map + xG", "Umpan terbaik (xT)", "Radar pemain"])

with tab_shot:
    shots = load_shots(match_id)
    left, right = st.columns([2, 1])
    with left:
        st.pyplot(shot_map(shots))
    with right:
        st.metric("Total xG", f"{shots['statsbomb_xg'].sum():.2f}")
        st.metric("Gol", int((shots["outcome"] == "Goal").sum()))
        st.metric("Tembakan", len(shots))
        st.dataframe(
            shots.nlargest(8, "statsbomb_xg")[
                ["player_name", "minute", "statsbomb_xg", "outcome"]
            ].round(3),
            hide_index=True,
            use_container_width=True,
        )

with tab_xt:
    xt = load_xt(match_id)
    st.write(
        "Nilai xT berasal dari model grid 16×12. Kolom `xt_gain` adalah "
        "tambahan ancaman yang diciptakan umpan, bukan jumlah assist."
    )
    if xt.empty:
        st.warning("Belum ada data xT. Jalankan: python -m src.models.xt")
    else:
        st.dataframe(
            xt.rename(
                columns={
                    "player_name": "pemain",
                    "team_name": "tim",
                    "minute": "menit",
                    "xt_start": "xT awal",
                    "xt_end": "xT akhir",
                    "xt_gain": "tambahan xT",
                }
            ).round(4),
            hide_index=True,
            use_container_width=True,
        )

with tab_radar:
    clusters = load_clusters()
    if clusters.empty:
        st.warning("Belum ada clusters.csv. Jalankan: python -m src.models.clustering")
    else:
        inliers = clusters[~clusters["is_outlier"]]
        players = inliers.sort_values("player_name")
        name = st.selectbox("Pilih pemain", players["player_name"])
        row = players.loc[players["player_name"] == name].iloc[0]
        cluster_rows = inliers[inliers["cluster"] == row["cluster"]]

        feature_columns = [
            column for column in players.columns if column.endswith("_p90")
        ]
        # Z-score antar pemain supaya sumbu radar bisa dibandingkan.
        z_all = (players[feature_columns] - players[feature_columns].mean()) / players[
            feature_columns
        ].std(ddof=0)
        z_player = z_all.loc[row.name]
        z_cluster = z_all.loc[cluster_rows.index].mean()

        left, right = st.columns([1, 1])
        with left:
            st.pyplot(
                radar(z_player, z_cluster, str(row["player_name"]), str(row["cluster_name"]))
            )
        with right:
            st.metric("Cluster", str(row["cluster_name"]))
            st.metric("Menit", int(row["minutes"]))
            st.metric("Posisi", str(row["position"]))
            st.write(
                "Sumbu radar adalah z-score antar pemain. Garis putus-putus = "
                "rata-rata cluster."
            )
