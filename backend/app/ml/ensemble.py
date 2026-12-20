"""Combine component scores into the final score and verdict (FR-011, SRS A.2)."""

from app.core.config import get_settings
from app.schemas.analysis import Verdict


def combine(roberta: float | None, stylometric: float | None, domain: float | None) -> float:
    """Weighted average of available components, weights renormalised. Returns 0-100."""
    s = get_settings()
    parts = [
        (roberta, s.weight_roberta),
        (stylometric, s.weight_stylometric),
        (domain, s.weight_domain),
    ]
    available = [(v, w) for v, w in parts if v is not None]
    if not available:
        raise ValueError("At least one component score is required.")
    total_w = sum(w for _, w in available)
    return round(100 * sum(v * w for v, w in available) / total_w, 2)


def to_verdict(score: float) -> Verdict:
    s = get_settings()
    if score > s.uncertain_high:
        return Verdict.REAL
    if score < s.uncertain_low:
        return Verdict.FAKE
    return Verdict.UNCERTAIN
