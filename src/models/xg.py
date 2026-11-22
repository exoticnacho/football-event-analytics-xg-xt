"""Model xG: logistic regression, LightGBM, dan dua baseline.

Aturan yang dipegang:
- split kronologis per tanggal laga (bukan acak)
- dua baseline: konversi rata-rata liga, dan frekuensi gol per zona tembakan
- metrik: log loss, Brier, AUC, kurva kalibrasi
- perbandingan eksplisit: split acak vs kronologis
- generalisasi: latih La Liga 2020/21, uji Piala Dunia 2022

Jalankan:
    python -m src.models.xg
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.config import PROJECT_ROOT
from src.eval.calibration import calibration_table, plot_calibration
from src.eval.metrics import evaluate
from src.features.xg_features import (
    BOOLEAN,
    CATEGORICAL,
    NUMERIC,
    build_shot_features,
    load_shots,
    shot_zone,
)

LALIGA = 11
WORLD_CUP = 43
RANDOM_STATE = 42
REPORTS = PROJECT_ROOT / "reports"
MODELS = PROJECT_ROOT / "models"

# LightGBM 4.6 + scikit-learn 1.7 selalu mengingat nama fitur walau dilatih
# dengan numpy, lalu memperingatkan saat predict. Peringatan ini tidak
# memengaruhi hasil; dibungkam agar log evaluasi tetap terbaca.
warnings.filterwarnings("ignore", message="X does not have valid feature names")


# --------------------------------------------------------------------------- #
# Split
# --------------------------------------------------------------------------- #
def chronological_split(frame: pd.DataFrame, test_fraction: float = 0.2):
    """20% laga terakhir (berdasarkan tanggal) menjadi test."""
    dates = np.sort(frame["match_date"].unique())
    cutoff = dates[int(len(dates) * (1 - test_fraction))]
    train = frame[frame["match_date"] < cutoff]
    test = frame[frame["match_date"] >= cutoff]
    return train, test, pd.Timestamp(cutoff)


def random_split(frame: pd.DataFrame, n_test: int, seed: int = RANDOM_STATE):
    """Split acak dengan ukuran test sama persis dengan split kronologis."""
    rng = np.random.default_rng(seed)
    indices = rng.permutation(len(frame))
    test_index = indices[:n_test]
    train_index = indices[n_test:]
    return frame.iloc[train_index], frame.iloc[test_index], None


# --------------------------------------------------------------------------- #
# Model
# --------------------------------------------------------------------------- #
def build_preprocessor() -> ColumnTransformer:
    preprocessor = ColumnTransformer(
        [
            ("num", StandardScaler(), NUMERIC),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CATEGORICAL,
            ),
            ("bool", "passthrough", BOOLEAN),
        ]
    )
    # Paksa keluaran numpy. Tanpa ini LightGBM menerima nama kolom sintetis
    # saat fit lalu memperingatkan ketidakcocokan nama saat predict.
    preprocessor.set_output(transform="default")
    return preprocessor


def make_logistic() -> Pipeline:
    return Pipeline(
        [
            ("prep", build_preprocessor()),
            (
                "model",
                LogisticRegression(
                    C=1.0, max_iter=2000, solver="lbfgs", random_state=RANDOM_STATE
                ),
            ),
        ]
    )


class _NumpyLGBM(LGBMClassifier):
    """LightGBM yang selalu menerima numpy, bukan DataFrame.

    sklearn 1.7 memberi nama kolom sintetis pada keluaran ColumnTransformer di
    dalam Pipeline; LightGBM lalu mengingat nama itu dan memperingatkan saat
    predict. Konversi eksplisit menghilangkan peringatan tanpa mengubah model.
    """

    def fit(self, X, y, **kwargs):
        return super().fit(np.asarray(X), y, **kwargs)


def make_gbm() -> Pipeline:
    return Pipeline(
        [
            ("prep", build_preprocessor()),
            (
                "model",
                _NumpyLGBM(
                    n_estimators=500,
                    learning_rate=0.03,
                    num_leaves=15,
                    min_child_samples=40,
                    subsample=0.9,
                    colsample_bytree=0.9,
                    reg_lambda=1.0,
                    random_state=RANDOM_STATE,
                    verbose=-1,
                ),
            ),
        ]
    )


# --------------------------------------------------------------------------- #
# Baseline
# --------------------------------------------------------------------------- #
class LeagueAverageBaseline:
    """Baseline (a): semua tembakan diberi probabilitas konversi rata-rata liga."""

    def fit(self, X: pd.DataFrame, y):
        self.rate_ = float(np.mean(y))
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        p = np.full(len(X), self.rate_)
        return np.column_stack([1 - p, p])


class ZoneFrequencyBaseline:
    """Baseline (b): probabilitas = frekuensi gol pada zona tembakan yang sama.

    Zona dihitung dari posisi tembakan (6 x 4). Zona yang tidak ada di data
    latih memakai rata-rata liga.
    """

    def fit(self, X: pd.DataFrame, y):
        self.rate_ = float(np.mean(y))
        zones = shot_zone(X["location_x"], X["location_y"])
        table = (
            pd.DataFrame({"zone": zones, "y": np.asarray(y)})
            .groupby("zone")
            .agg(n=("y", "size"), rate=("y", "mean"))
        )
        # Zona dengan < 10 tembakan terlalu berisik; pakai rata-rata liga.
        table.loc[table["n"] < 10, "rate"] = self.rate_
        self.table_ = table["rate"]
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        zones = shot_zone(X["location_x"], X["location_y"])
        p = zones.map(self.table_).fillna(self.rate_).to_numpy(dtype=float)
        return np.column_stack([1 - p, p])


# --------------------------------------------------------------------------- #
# Evaluasi
# --------------------------------------------------------------------------- #
def fit_and_evaluate(train: pd.DataFrame, test: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    y_train = train["is_goal"]
    y_test = test["is_goal"]

    fitted: dict[str, object] = {}
    rows = []

    for name, model in (
        ("logistic", make_logistic()),
        ("lightgbm", make_gbm()),
        ("baseline_liga", LeagueAverageBaseline()),
        ("baseline_zona", ZoneFrequencyBaseline()),
    ):
        model.fit(train, y_train)
        proba = model.predict_proba(test)[:, 1]
        metrics = evaluate(y_test, proba)
        rows.append({"model": name, **metrics})
        fitted[name] = model

    return pd.DataFrame(rows), fitted


def error_examples(test: pd.DataFrame, proba: np.ndarray, n: int = 3) -> pd.DataFrame:
    """Tembakan dengan kesalahan paling informatif (bukan sekadar paling besar)."""
    out = test.copy()
    out["pred_xg"] = proba
    out["error"] = out["is_goal"] - out["pred_xg"]

    # Prioritas: gol yang diprediksi sangat rendah, dan bukan-gol yang diprediksi tinggi.
    missed_goals = out[out["is_goal"] == 1].nsmallest(2, "pred_xg")
    false_alarms = out[out["is_goal"] == 0].nlargest(1, "pred_xg")
    picked = pd.concat([missed_goals, false_alarms]).head(n)

    columns = [
        "player_name",
        "player_id",
        "match_id",
        "minute",
        "distance",
        "angle",
        "body_part",
        "technique",
        "play_pattern",
        "under_pressure",
        "is_goal",
        "pred_xg",
        "statsbomb_xg",
    ]
    return picked[columns].reset_index(drop=True)


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:  # pragma: no cover
        pass

    REPORTS.mkdir(exist_ok=True)
    MODELS.mkdir(exist_ok=True)

    raw = load_shots()
    frame = build_shot_features(raw)
    print(f"total tembakan: {len(frame)} (gol {frame['is_goal'].sum()})")

    laliga = frame[frame["competition_id"] == LALIGA]
    world_cup = frame[frame["competition_id"] == WORLD_CUP]
    print(f"La Liga: {len(laliga)} tembakan | Piala Dunia: {len(world_cup)} tembakan")

    # --- split kronologis ---
    train_chr, test_chr, cutoff = chronological_split(laliga)
    print(
        f"train {len(train_chr)} | test {len(test_chr)} "
        f"(sejak {cutoff.date() if cutoff is not None else '-'})"
    )
    table_chrono, models_chrono = fit_and_evaluate(train_chr, test_chr)
    table_chrono.insert(0, "split", "kronologis")

    # --- split acak, ukuran test sama ---
    train_rnd, test_rnd, _ = random_split(laliga, n_test=len(test_chr))
    table_random, _ = fit_and_evaluate(train_rnd, test_rnd)
    table_random.insert(0, "split", "acak")

    comparison = pd.concat([table_chrono, table_random], ignore_index=True)
    comparison.to_csv(REPORTS / "metrics_xg_split.csv", index=False)
    print("\n== split kronologis vs acak ==")
    print(comparison.pivot(index="model", columns="split", values="log_loss").round(4))

    # --- generalisasi: latih semua La Liga, uji Piala Dunia ---
    table_wc, models_wc = fit_and_evaluate(laliga, world_cup)
    table_wc.insert(0, "split", "latih La Liga / uji Piala Dunia")
    table_wc.to_csv(REPORTS / "metrics_xg_worldcup.csv", index=False)
    print("\n== generalisasi ke Piala Dunia 2022 ==")
    print(table_wc[["model", "n", "goals", "log_loss", "brier", "auc"]].round(4))

    # --- kalibrasi: dua model pada split kronologis ---
    for model_name in ("logistic", "lightgbm"):
        candidate = models_chrono[model_name]
        proba_chrono = candidate.predict_proba(test_chr)[:, 1]
        calib = calibration_table(test_chr["is_goal"], proba_chrono)
        calib.to_csv(REPORTS / f"calibration_xg_{model_name}.csv", index=False)
        plot_calibration(
            test_chr["is_goal"],
            proba_chrono,
            REPORTS / "figures" / f"calibration_xg_{model_name}.png",
            title=f"Kalibrasi xG {model_name} (La Liga, split kronologis)",
        )
        if model_name == "logistic":
            print("\n== kalibrasi logistic (10 bin) ==")
            print(calib.round(3).to_string(index=False))

    # --- error analysis dari Piala Dunia, memakai model terbaik ---
    best_name = "logistic"
    best_wc = models_wc[best_name]
    proba_wc = best_wc.predict_proba(world_cup)[:, 1]
    examples = error_examples(world_cup, proba_wc)
    examples.to_csv(REPORTS / "error_examples_xg.csv", index=False)
    print(f"\n== 3 contoh kesalahan ({best_name}, Piala Dunia) ==")
    print(examples.round(3).to_string(index=False))

    # --- simpan model + ringkasan ---
    joblib.dump(models_wc["logistic"], MODELS / "xg_logistic.joblib")
    joblib.dump(models_wc["lightgbm"], MODELS / "xg_lightgbm.joblib")

    summary = {
        "n_shots_laliga": int(len(laliga)),
        "n_shots_worldcup": int(len(world_cup)),
        "cutoff_kronologis": str(cutoff),
        "log_loss": {
            row["model"]: {
                "kronologis": float(
                    table_chrono.loc[table_chrono.model == row["model"], "log_loss"].iloc[0]
                ),
                "acak": float(
                    table_random.loc[table_random.model == row["model"], "log_loss"].iloc[0]
                ),
                "world_cup": float(
                    table_wc.loc[table_wc.model == row["model"], "log_loss"].iloc[0]
                ),
            }
            for row in table_chrono.to_dict("records")
        },
    }
    (REPORTS / "metrics_xg_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print("\nartefak: reports/metrics_xg_*.{csv,json}, reports/figures/calibration_xg.png")


if __name__ == "__main__":
    main()
