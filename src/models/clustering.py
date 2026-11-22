"""Clustering gaya bermain pemain dari fitur per-90.

Kenapa per-90: pemain dengan 900 menit akan terlihat "lebih aktif" hanya karena
lebih sering bermain kalau memakai total. Semua fitur dibagi menit bermain.

Alur:
1. ambil fitur per-90 (minimal 270 menit = 3 laga penuh)
2. buang kiper (perannya berbeda dan akan membentuk cluster sendiri)
3. deteksi outlier dengan IsolationForest dan laporkan terpisah
4. StandardScaler (wajib: skala pressures ~20/90 vs goals ~0.3/90)
5. pilih k lewat silhouette + stabilitas bootstrap
6. profil radar + nama gaya bermain

Jalankan:
    python -m src.models.clustering
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from src.config import PROJECT_ROOT, get_engine

MIN_MINUTES = 270
K_RANGE = range(3, 9)
N_BOOTSTRAP = 30
RANDOM_STATE = 42
REPORTS = PROJECT_ROOT / "reports"

FEATURES = {
    "shots": "Tembakan",
    "goals": "Gol",
    "xg": "xG",
    "passes": "Umpan",
    "progressive_passes": "Umpan progresif",
    "final_third_passes": "Umpan ke sepertiga akhir",
    "carries": "Carry",
    "pressures": "Tekanan",
    "tackles": "Tekel",
    "interceptions": "Intersepsi",
    "dribbles": "Dribble",
}


def load_player_stats() -> pd.DataFrame:
    query = """
        WITH minutes AS (
            SELECT player_id, SUM(minutes) AS minutes
            FROM lineups
            WHERE minutes IS NOT NULL
            GROUP BY player_id
        ),
        primary_position AS (
            SELECT DISTINCT ON (player_id)
                player_id,
                position
            FROM lineups
            WHERE position IS NOT NULL
            ORDER BY player_id, minutes DESC NULLS LAST
        )
        SELECT
            pl.player_id,
            pl.player_name,
            pp.position,
            m.minutes,
            COUNT(*) FILTER (WHERE e.event_type = 'Shot')                AS shots,
            COUNT(*) FILTER (
                WHERE e.event_type = 'Shot' AND e.shot_outcome = 'Goal'
            )                                                            AS goals,
            COALESCE(SUM(e.shot_statsbomb_xg) FILTER (
                WHERE e.event_type = 'Shot'
            ), 0)                                                        AS xg,
            COUNT(*) FILTER (WHERE e.event_type = 'Pass')                AS passes,
            COUNT(*) FILTER (
                WHERE e.event_type = 'Pass'
                  AND e.end_location_x - e.location_x >= 10
            )                                                            AS progressive_passes,
            COUNT(*) FILTER (
                WHERE e.event_type = 'Pass'
                  AND e.end_location_x >= 80
                  AND e.location_x < 80
            )                                                            AS final_third_passes,
            COUNT(*) FILTER (WHERE e.event_type = 'Carry')               AS carries,
            COUNT(*) FILTER (WHERE e.event_type = 'Pressure')            AS pressures,
            COUNT(*) FILTER (
                WHERE e.event_type = 'Duel'
                  AND e.raw #>> '{duel,type,name}' = 'Tackle'
            )                                                            AS tackles,
            COUNT(*) FILTER (WHERE e.event_type = 'Interception')        AS interceptions,
            COUNT(*) FILTER (WHERE e.event_type = 'Dribble')             AS dribbles
        FROM events e
        JOIN players pl   ON pl.player_id = e.player_id
        JOIN minutes m    ON m.player_id = e.player_id
        LEFT JOIN primary_position pp ON pp.player_id = e.player_id
        WHERE e.player_id IS NOT NULL
          AND COALESCE(e.period, 1) <= 4
        GROUP BY pl.player_id, pl.player_name, pp.position, m.minutes
        HAVING m.minutes >= %s
    """
    engine = get_engine()
    try:
        frame = pd.read_sql_query(query, engine, params=(MIN_MINUTES,))
    finally:
        engine.dispose()
    return frame


def to_per90(frame: pd.DataFrame) -> pd.DataFrame:
    counts = [column for column in frame.columns if column not in (
        "player_id", "player_name", "position", "minutes"
    )]
    out = frame.copy()
    for column in counts:
        out[f"{column}_p90"] = out[column] * 90.0 / out["minutes"]
    return out


def choose_k(X: np.ndarray, k_values=K_RANGE, seed: int = RANDOM_STATE) -> pd.DataFrame:
    rows = []
    for k in k_values:
        labels = KMeans(n_clusters=k, n_init=20, random_state=seed).fit_predict(X)
        silhouette = silhouette_score(X, labels)

        rng = np.random.default_rng(seed)
        scores = []
        for _ in range(N_BOOTSTRAP):
            indices = rng.integers(0, len(X), size=len(X))
            unique = np.unique(indices)
            if len(unique) < k * 3:
                continue
            sample = X[unique]
            sample_labels = KMeans(
                n_clusters=k, n_init=10, random_state=seed
            ).fit_predict(sample)
            scores.append(adjusted_rand_score(labels[unique], sample_labels))

        rows.append(
            {
                "k": k,
                "silhouette": silhouette,
                "ari_mean": float(np.mean(scores)) if scores else float("nan"),
                "ari_std": float(np.std(scores)) if scores else float("nan"),
                "sizes": np.bincount(labels, minlength=k).tolist(),
            }
        )
    return pd.DataFrame(rows)


def name_cluster(profile: pd.Series, top_n: int = 2) -> str:
    top = profile.sort_values(ascending=False).head(top_n)
    return " + ".join(
        FEATURES.get(name.replace("_p90", ""), name) for name in top.index
    )


def plot_radar(profiles: pd.DataFrame, names: dict[int, str], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = [
        FEATURES.get(column.replace("_p90", ""), column)
        for column in profiles.columns
    ]
    angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
    angles += angles[:1]

    k = len(profiles)
    columns = 2 if k > 3 else k
    rows = int(np.ceil(k / columns))
    fig, axes = plt.subplots(
        rows, columns, figsize=(5 * columns, 5 * rows), subplot_kw={"polar": True}
    )
    axes = np.atleast_1d(axes).ravel()

    for index, (cluster_id, profile) in enumerate(profiles.iterrows()):
        ax = axes[index]
        values = profile.tolist() + [profile.iloc[0]]
        ax.plot(angles, values, linewidth=1.5)
        ax.fill(angles, values, alpha=0.15)
        ax.set_xticks(angles[:-1])
        ax.set_xticklabels(labels, fontsize=7)
        ax.set_title(
            f"Cluster {cluster_id}: {names.get(cluster_id, '')}", fontsize=9, pad=12
        )
        ax.set_yticklabels([])

    for extra in range(index + 1, len(axes)):
        axes[extra].axis("off")

    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:  # pragma: no cover
        pass

    REPORTS.mkdir(exist_ok=True)

    frame = load_player_stats()
    print(f"pemain dengan >= {MIN_MINUTES} menit: {len(frame)}")

    outfield = frame[~frame["position"].eq("Goalkeeper")].copy()
    print(f"tanpa kiper: {len(outfield)}")

    featured = to_per90(outfield)
    feature_columns = [f"{column}_p90" for column in FEATURES]
    X_raw = featured[feature_columns].to_numpy(dtype=float)

    scaler = StandardScaler()
    X = scaler.fit_transform(X_raw)

    # Outlier eksplisit: dilaporkan, lalu dikeluarkan dari perhitungan silhouette.
    outlier_model = IsolationForest(
        n_estimators=300, contamination=0.05, random_state=RANDOM_STATE
    )
    outlier_flag = outlier_model.fit_predict(X) == -1
    outliers = featured[outlier_flag].copy()
    print(f"outlier terdeteksi: {len(outliers)}")
    for row in outliers.nlargest(8, "shots_p90").itertuples():
        print(f"  {row.player_name:35s} shots/90={row.shots_p90:.2f}")

    X_inliers = X[~outlier_flag]
    inlier_frame = featured[~outlier_flag].reset_index(drop=True)

    stability = choose_k(X_inliers)
    print("\n== pemilihan k ==")
    print(stability[["k", "silhouette", "ari_mean", "ari_std"]].round(3).to_string(index=False))
    stability.to_csv(REPORTS / "cluster_stability.csv", index=False)

    best_k = int(stability.loc[stability["silhouette"].idxmax(), "k"])
    print(f"k terpilih (silhouette tertinggi): {best_k}")

    model = KMeans(n_clusters=best_k, n_init=50, random_state=RANDOM_STATE)
    labels = model.fit_predict(X_inliers)
    inlier_frame["cluster"] = labels

    means = inlier_frame.groupby("cluster")[feature_columns].mean()
    zprofiles = pd.DataFrame(
        scaler.transform(means.to_numpy()), columns=feature_columns, index=means.index
    )
    names = {
        cluster_id: name_cluster(zprofiles.loc[cluster_id])
        for cluster_id in zprofiles.index
    }

    print("\n== ukuran cluster ==")
    print(inlier_frame["cluster"].value_counts().sort_index().to_string())
    print("\n== nama gaya bermain (2 fitur paling menonjol) ==")
    for cluster_id, name in names.items():
        print(f"  cluster {cluster_id}: {name}")

    print("\n== profil rata-rata per 90 ==")
    print(means.round(2).to_string())

    inlier_frame["cluster_name"] = inlier_frame["cluster"].map(names)
    identity = ["player_id", "player_name", "position", "minutes"]
    clusters = inlier_frame[
        identity + feature_columns + ["cluster", "cluster_name"]
    ].copy()
    clusters["is_outlier"] = False
    outliers_out = outliers[identity + feature_columns].copy()
    outliers_out["cluster"] = -1
    outliers_out["cluster_name"] = "outlier"
    outliers_out["is_outlier"] = True

    combined = pd.concat([clusters, outliers_out], ignore_index=True)
    combined.to_csv(REPORTS / "clusters.csv", index=False)
    means.to_csv(REPORTS / "cluster_profiles.csv")
    plot_radar(
        zprofiles,
        names,
        REPORTS / "figures" / "cluster_radar.png",
    )
    print("\nartefak: reports/clusters.csv, reports/cluster_stability.csv, "
          "reports/cluster_profiles.csv, reports/figures/cluster_radar.png")


if __name__ == "__main__":
    main()
