"""Cheap English check (assumption A1, FR-009): Latin script plus a share of very common English words."""
import re

_COMMON = frozenset(
    "the of and to in is that it for was on with as by at from his her they be are this have not or an "
    "had but we you their has said will been were its who which more one all there when what if about "
    "after would new than into over also out can up so no says year people".split()
)


def looks_english(text: str, min_ratio: float = 0.12) -> bool:
    letters = sum(c.isalpha() for c in text)
    if letters and sum(c.isascii() and c.isalpha() for c in text) / letters < 0.8:
        return False  # mostly non-Latin script
    words = re.findall(r"[A-Za-z']+", text.lower())
    if len(words) < 5:
        return True  # too little to judge
    return sum(w in _COMMON for w in words) / len(words) >= min_ratio
