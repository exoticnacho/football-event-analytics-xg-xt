"""Metrik evaluasi xG: log loss, Brier, AUC.

Akurasi sengaja tidak dipakai: pada xG, kelas positif hanya ~10%, jadi model
yang selalu menebak "bukan gol" sudah 90% akurat tetapi tidak berguna.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score


def _as_arrays(y_true, y_prob) -> tuple[np.ndarray, np.ndarray]:
    y = np.asarray(y_true, dtype=int)
    p = np.clip(np.asarray(y_prob, dtype=float), 1e-6, 1 - 1e-6)
    return y, p


def logloss(y_true, y_prob) -> float:
    y, p = _as_arrays(y_true, y_prob)
    return float(log_loss(y, p, labels=[0, 1]))


def brier(y_true, y_prob) -> float:
    y, p = _as_arrays(y_true, y_prob)
    return float(brier_score_loss(y, p))


def auc(y_true, y_prob) -> float:
    y, p = _as_arrays(y_true, y_prob)
    if len(np.unique(y)) < 2:
        return float("nan")
    return float(roc_auc_score(y, p))


def evaluate(y_true, y_prob) -> dict[str, float]:
    """Satu baris metrik untuk satu model pada satu test set."""
    return {
        "n": int(len(y_true)),
        "goals": int(np.asarray(y_true).sum()),
        "log_loss": logloss(y_true, y_prob),
        "brier": brier(y_true, y_prob),
        "auc": auc(y_true, y_prob),
    }
