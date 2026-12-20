"""Sensationalism, clickbait and sentiment (FR-013). Rule/lexicon based: fast, explainable, no model download."""
import re

from app.schemas.analysis import InputType, LinguisticIndicators

SENSATIONAL_WORDS = frozenset(
    """shocking unbelievable incredible outrageous explosive bombshell horrifying terrifying stunning
    devastating exposed exposes leaked secret secrets hoax scandal conspiracy cover-up coverup miracle
    banned censored destroyed slammed obliterated insane crazy disgusting evil traitor traitors
    breaking urgent warning panic chaos massive""".split()
)
CLICKBAIT_PATTERNS = [
    r"\byou won'?t believe\b",
    r"\bwhat happened next\b",
    r"\bthis (one )?(simple )?(trick|secret|hack)\b",
    r"\b(doctors|experts|scientists) (hate|don'?t want)\b",
    r"\bwill (blow|shock|amaze) your\b",
    r"\bnumber \d+ will\b",
    r"^\s*\d+\s+(things|reasons|ways|facts|signs|secrets)\b",
    r"\bhere'?s (why|what|how)\b",
    r"\bthe (truth|real reason) (about|behind)\b",
]
NEGATIVE = frozenset(
    """attack attacks war killed kill kills death dead crisis fear threat threats danger dangerous crash fail
    fails failed failure collapse corrupt corruption lies lie fraud hate anger angry violence violent
    victim victims disaster tragedy terrible horrible worst bad cruel""".split()
)
POSITIVE = frozenset(
    """win wins won success successful improve improved improvement growth hope good great best agree agreed
    peace safe benefit benefits support supported celebrate progress recover recovery help helped
    helps positive""".split()
)


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z][A-Za-z'-]*", text)


def sensationalism_score(text: str) -> float:
    words = _words(text)
    if not words:
        return 0.0
    n = len(words)
    caps = sum(1 for w in words if len(w) > 2 and w.isupper()) / n
    excl = (text.count("!") + 0.5 * text.count("?!")) / n
    lex = sum(w.lower() in SENSATIONAL_WORDS for w in words) / n
    raw = 4.0 * caps + 6.0 * excl + 5.0 * lex
    return round(min(1.0, raw), 3)


def is_clickbait(headline: str) -> bool:
    h = headline.lower()
    hits = sum(bool(re.search(p, h)) for p in CLICKBAIT_PATTERNS)
    words = _words(headline)
    if words and sum(1 for w in words if len(w) > 2 and w.isupper()) / len(words) > 0.3:
        hits += 1
    if headline.count("!") >= 2:
        hits += 1
    if any(w.lower() in SENSATIONAL_WORDS for w in words) and ("?" in headline or "!" in headline):
        hits += 1
    return hits >= 1


def sentiment(text: str) -> tuple[str, float]:
    words = [w.lower() for w in _words(text)]
    if not words:
        return "neutral", 0.0
    pos = sum(w in POSITIVE for w in words)
    neg = sum(w in NEGATIVE for w in words)
    net = (pos - neg) / len(words)
    intensity = round(min(1.0, abs(net) * 12), 3)
    if intensity < 0.08:
        return "neutral", intensity
    return ("positive" if net > 0 else "negative"), intensity


def analyze_text(input_type: InputType, text: str, headline: str | None = None) -> LinguisticIndicators:
    """`headline` is the page title for URL input, so clickbait can be judged for links too."""
    label, intensity = sentiment(text)
    clickbait = None
    if input_type == InputType.headline:
        clickbait = is_clickbait(text)
    elif headline:
        clickbait = is_clickbait(headline)
    return LinguisticIndicators(
        sensationalism=sensationalism_score(text),
        clickbait=clickbait,
        sentiment=label,
        sentiment_intensity=intensity,
    )
