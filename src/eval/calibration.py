"""Kurva kalibrasi: bandingkan probabilitas yang dijanjikan dengan frekuensi nyata.

Cara baca: kalau model bilang 0.20 pada suatu bin, dari semua tembakan di bin itu
harusnya sekitar 20% berbuah gol. Kalau observed > expected, model terlalu pesimis.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def calibration_table(y_true, y_prob, n_bins: int = 10) -> pd.DataFrame:
    """Tabel expected vs observed per bin kuantil."""
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(y_prob, dtype=float)

    # qcut pada prediksi: tiap bin punya jumlah tembakan yang kurang lebih sama.
    bins = pd.qcut(p, q=min(n_bins, len(np.unique(p))), duplicates="drop")
    frame = pd.DataFrame({"p": p, "y": y, "bin": bins})

    table = (
        frame.groupby("bin", observed=True)
        .agg(n=("y", "size"), expected=("p", "mean"), observed=("y", "mean"))
        .reset_index(drop=True)
    )
    table["gap"] = table["observed"] - table["expected"]
    return table


def plot_calibration(
    y_true, y_prob, path: str | Path, title: str = "Kalibrasi xG"
) -> Path:
    """Simpan gambar kalibrasi (butuh matplotlib)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    table = calibration_table(y_true, y_prob)
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot([0, 1], [0, 1], linestyle="--", color="grey", label="sempurna")
    ax.plot(table["expected"], table["observed"], marker="o", label="model")
    ax.set_xlabel("xG yang diprediksi (rata-rata per bin)")
    ax.set_ylabel("fraksi gol nyata")
    ax.set_title(title)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
