"""Stylometric classifier (FR-011). Writing-style features -> probability the text is REAL.

If `<model_dir>/stylometric.joblib` exists (trained by ml/train_baseline.py) it is used;
otherwise a transparent heuristic is used so the pipeline works from day one.
"""
import logging
import re
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.services.linguistic import SENSATIONAL_WORDS

log = logging.getLogger(__name__)

FEATURE_NAMES = [
    "caps_ratio", "exclam_per_100w", "question_per_100w", "avg_sentence_len",
    "avg_word_len", "quote_per_100w", "digit_ratio", "sensational_ratio",
]  # fmt: skip


def features(text: str) -> list[float]:
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", text)
    n = max(len(words), 1)
    sentences = [s for s in re.split(r"[.!?]+\s", text) if s.strip()]
    letters = [c for c in text if c.isalpha()]
    return [
        sum(1 for w in words if len(w) > 2 and w.isupper()) / n,
        100 * text.count("!") / n,
        100 * text.count("?") / n,
        n / max(len(sentences), 1),
        sum(len(w) for w in words) / n,
        100 * (text.count('"') + text.count("\u201c")) / n,
        sum(c.isdigit() for c in text) / max(len(text), 1),
        sum(w.lower() in SENSATIONAL_WORDS for w in words) / n,
    ] if letters else [0.0] * len(FEATURE_NAMES)


def heuristic_score(text: str) -> float:
    caps, excl, _q, sent_len, _wl, _quote, _digit, sens = features(text)
    penalty = 3.0 * caps + 0.35 * excl + 6.0 * sens
    if sent_len > 45:  # run-on writing
        penalty += 0.1
    return round(max(0.05, min(0.95, 0.85 - penalty)), 4)


@lru_cache
def _load():
    path = Path(get_settings().model_dir) / "stylometric.joblib"
    if path.exists():
        try:
            import joblib

            return joblib.load(path)
        except Exception as exc:  # noqa: BLE001
            log.warning("Could not load %s (%s); using heuristic", path, exc)
    return None


def predict_real(text: str) -> float:
    model = _load()
    if model is not None:
        try:
            return float(model.predict_proba([features(text)])[0][1])
        except Exception as exc:  # noqa: BLE001
            log.warning("Stylometric model failed (%s); using heuristic", exc)
    return heuristic_score(text)
