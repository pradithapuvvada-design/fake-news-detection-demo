"""
Main text classifier: P(REAL) for a piece of text, plus word-level explanations.

Selection order (first that works):
  1. RoBERTa fine-tuned model in <model_dir>/roberta (needs torch + transformers, requirements-ml.txt)
  2. TF-IDF + logistic regression in <model_dir>/baseline.joblib (ml/train_baseline.py)
  3. a tiny demo model trained on app/ml/demo_data.py (only so a fresh clone runs; NOT accurate)
"""
import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings
from app.schemas.analysis import ShapToken

log = logging.getLogger(__name__)
_WORD_RE = re.compile(r"\S+")
_STRIP_RE = re.compile(r"^\W+|\W+$")


class TextClassifier(Protocol):
    version: str

    def predict_real(self, text: str) -> float: ...

    def explain(self, text: str) -> list[ShapToken]: ...


def chunk_words(text: str, size: int = 300, overlap: int = 50) -> list[str]:
    """Split long text into overlapping word windows (FR-012). Short text is returned as one chunk."""
    words = text.split()
    if len(words) <= size:
        return [text]
    step = max(size - overlap, 1)
    chunks = [" ".join(words[i : i + size]) for i in range(0, len(words), step)]
    if len(chunks) > 1 and len(chunks[-1].split()) <= overlap:  # drop a tail that is only overlap
        chunks.pop()
    return chunks


def _normalize(weights: list[float]) -> list[float]:
    peak = max((abs(w) for w in weights), default=0.0)
    return [round(w / peak, 3) if peak > 0 else 0.0 for w in weights]


@dataclass
class BaselineClassifier:
    """TF-IDF + logistic regression. For a linear model the per-word contribution
    (coefficient x tf-idf value) is the exact linear SHAP value with a zero baseline."""

    pipeline: object
    version: str

    def predict_real(self, text: str) -> float:
        return float(self.pipeline.predict_proba([text])[0][1])

    def explain(self, text: str) -> list[ShapToken]:
        vec = self.pipeline.steps[0][1]
        clf = self.pipeline.steps[-1][1]
        words = _WORD_RE.findall(text)[: get_settings().explain_max_words]
        row = vec.transform([text])
        vocab = vec.vocabulary_
        contrib: dict[str, float] = {}
        for feat, idx in vocab.items():
            if " " in feat:
                continue  # bigrams are not attributed to single words
            val = row[0, idx]
            if val:
                contrib[feat] = float(clf.coef_[0][idx] * val)
        counts: dict[str, int] = {}
        keys = []
        for w in words:
            k = _STRIP_RE.sub("", w).lower()
            keys.append(k)
            counts[k] = counts.get(k, 0) + 1
        raw = [contrib.get(k, 0.0) / counts[k] if k else 0.0 for k in keys]
        return [ShapToken(token=w, weight=x) for w, x in zip(words, _normalize(raw), strict=True)]


class RobertaClassifier:
    """Fine-tuned RoBERTa with SHAP explanations. Loaded from a local folder (no runtime download)."""

    MAX_CHUNKS = 8  # latency guard on very long articles (NFR-P-01)

    def __init__(self, path: Path):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self._torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(path)
        self.model = AutoModelForSequenceClassification.from_pretrained(path).eval()
        label2id = {k.upper(): v for k, v in self.model.config.label2id.items()}
        self.real_idx = label2id.get("REAL", 1)
        self.version = f"roberta-{path.name}"
        self._explainer = None

    def predict_real(self, text: str) -> float:
        enc = self.tokenizer(
            text, truncation=True, max_length=512, stride=64, return_overflowing_tokens=True,
            padding=True, return_tensors="pt",
        )  # fmt: skip
        enc.pop("overflow_to_sample_mapping", None)
        enc = {k: v[: self.MAX_CHUNKS] for k, v in enc.items()}
        with self._torch.no_grad():
            probs = self._torch.softmax(self.model(**enc).logits, dim=-1)[:, self.real_idx]
        return float(probs.mean())  # FR-012: aggregate chunk scores

    def explain(self, text: str) -> list[ShapToken]:
        import shap
        from transformers import pipeline as hf_pipeline

        words = text.split()[: get_settings().explain_max_words]  # I-02: cap SHAP input
        snippet = " ".join(words)
        if self._explainer is None:
            pipe = hf_pipeline(
                "text-classification", model=self.model, tokenizer=self.tokenizer, top_k=None, truncation=True,
                max_length=512,
            )  # fmt: skip
            self._explainer = shap.Explainer(pipe)
        sv = self._explainer([snippet])[0]
        values = sv.values[:, self.real_idx]
        toks = [(t.strip(), v) for t, v in zip(sv.data, values, strict=True) if t.strip()]
        weights = _normalize([v for _, v in toks])
        return [ShapToken(token=t, weight=w) for (t, _), w in zip(toks, weights, strict=True)]


def _train_demo():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    from app.ml.demo_data import FAKE, REAL

    pipe = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", lowercase=True),
        LogisticRegression(max_iter=1000, C=3.0),
    )
    pipe.fit(REAL + FAKE, [1] * len(REAL) + [0] * len(FAKE))
    return pipe


@lru_cache
def get_classifier() -> TextClassifier:
    s = get_settings()
    model_dir = Path(s.model_dir)
    roberta_dir = Path(s.roberta_dir) if s.roberta_dir else model_dir / "roberta"
    if roberta_dir.exists():
        try:
            clf = RobertaClassifier(roberta_dir)
            log.info("Loaded RoBERTa model from %s", roberta_dir)
            return clf
        except Exception as exc:  # noqa: BLE001
            log.warning("RoBERTa model found but could not be loaded (%s); falling back", exc)
    baseline = model_dir / "baseline.joblib"
    if baseline.exists():
        import joblib

        log.info("Loaded baseline model from %s", baseline)
        return BaselineClassifier(joblib.load(baseline), version=s.model_version or "baseline-tfidf-lr")
    log.warning("No trained model found in %s: using the tiny DEMO model. Train a real one (ml/README.md).", model_dir)
    return BaselineClassifier(_train_demo(), version=s.model_version or "demo-bootstrap")
