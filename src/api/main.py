"""API P1: xG, xT, dan kemiripan pemain.

Jalankan dari root project:
    uvicorn src.api.main:app --reload --port 8000

Model xG harus sudah dilatih lebih dulu:
    python -m src.models.xg
"""

from __future__ import annotations

import time
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import StandardScaler

from src.config import PROJECT_ROOT, get_engine
from src.models.clustering import FEATURES, MIN_MINUTES, load_player_stats, to_per90

MODEL_PATH = PROJECT_ROOT / "models" / "xg_logistic.joblib"
LOG_PATH = PROJECT_ROOT / "reports" / "api.log"

app = FastAPI(title="Sports Analytics API", version="1.0.0")


# --------------------------------------------------------------------------- #
# Logging latency sederhana (G2)
# --------------------------------------------------------------------------- #
@app.middleware("http")
async def log_latency(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} "
            f"{request.method} {request.url.path} "
            f"{response.status_code} {elapsed_ms:.0f}ms\n"
        )
    response.headers["X-Response-Time-ms"] = f"{elapsed_ms:.0f}"
    return response


# --------------------------------------------------------------------------- #
# xG
# --------------------------------------------------------------------------- #
class ShotFeatures(BaseModel):
    distance: float = Field(ge=0, le=200, description="Jarak ke tengah gawang (yard)")
    angle: float = Field(ge=0, le=180, description="Sudut gawang (derajat)")
    body_part: str = "Right Foot"
    technique: str = "Normal"
    play_pattern: str = "Regular Play"
    under_pressure: bool = False
    first_time: bool = False
    is_penalty: bool = False
    one_on_one: bool = False
    open_goal: bool = False
    deflected: bool = False
    follows_dribble: bool = False


@lru_cache(maxsize=1)
def xg_model():
    if not MODEL_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail="Model xG belum ada. Jalankan: python -m src.models.xg",
        )
    return joblib.load(MODEL_PATH)


@app.post("/predict/xg")
def predict_xg(shot: ShotFeatures) -> dict[str, float]:
    frame = pd.DataFrame([shot.model_dump()])
    probability = float(xg_model().predict_proba(frame)[0, 1])
    return {"xg": round(probability, 4)}


# --------------------------------------------------------------------------- #
# xT
# --------------------------------------------------------------------------- #
@app.get("/xt/pass")
def top_xt_passes(
    match_id: int = Query(..., description="ID laga StatsBomb"),
    limit: int = Query(10, ge=1, le=100),
) -> list[dict]:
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
        frame = pd.read_sql_query(query, engine, params=(match_id, limit))
    finally:
        engine.dispose()

    if frame.empty:
        raise HTTPException(
            status_code=404,
            detail=f"Tidak ada data xT untuk match {match_id}. Jalankan python -m src.models.xt",
        )

    return [
        {
            "player": row.player_name,
            "team": row.team_name,
            "minute": int(row.minute),
            "xt_start": round(float(row.xt_start), 4),
            "xt_end": round(float(row.xt_end), 4),
            "xt_gain": round(float(row.xt_gain), 4),
        }
        for row in frame.itertuples(index=False)
    ]


# --------------------------------------------------------------------------- #
# Pemain mirip
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def player_matrix() -> tuple[pd.DataFrame, np.ndarray]:
    stats = to_per90(load_player_stats())
    columns = [f"{name}_p90" for name in FEATURES]
    scaled = StandardScaler().fit_transform(stats[columns].to_numpy(dtype=float))
    return stats.reset_index(drop=True), scaled


@app.get("/players/similar")
def similar_players(
    player_id: int,
    k: int = Query(5, ge=1, le=20),
) -> list[dict]:
    stats, matrix = player_matrix()
    matches = stats.index[stats["player_id"] == player_id]
    if len(matches) == 0:
        raise HTTPException(
            status_code=404,
            detail=f"player_id {player_id} tidak ada (minimum {MIN_MINUTES} menit).",
        )

    index = int(matches[0])
    similarity = cosine_similarity(matrix[index : index + 1], matrix)[0]
    order = np.argsort(-similarity)
    order = [i for i in order if i != index][:k]

    return [
        {
            "player_id": int(stats.iloc[i]["player_id"]),
            "player": stats.iloc[i]["player_name"],
            "position": stats.iloc[i]["position"],
            "minutes": int(stats.iloc[i]["minutes"]),
            "similarity": round(float(similarity[i]), 3),
        }
        for i in order
    ]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
