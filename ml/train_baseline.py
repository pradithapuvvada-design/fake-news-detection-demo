"""Trains the two classical models the API loads from <model_dir>:

  baseline.joblib      TF-IDF + logistic regression on the text           -> main classifier until RoBERTa is ready
  stylometric.joblib   logistic regression on writing-style features      -> stylometric component of the ensemble

Usage:  python train_baseline.py --csv data/WELFake_Dataset.csv --out-dir artifacts

CHECK THE LABELS before trusting any metric. The WELFake page says 0 = fake, 1 = real, but several users report
the opposite. Read a few rows of each class and pass --real-label accordingly. The API expects P(REAL).
Reports macro F1 and FAKE-class recall (NFR-ML-01 targets: both >= 0.85) and CPU latency per article (TBD-02).
"""
import argparse
import sys
import time
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.ml.stylometric import FEATURE_NAMES, features  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, help="CSV with columns title, text, label")
    ap.add_argument("--out-dir", default="artifacts")
    ap.add_argument("--real-label", type=int, default=1, help="value of the label column that means REAL")
    ap.add_argument("--max-rows", type=int, default=0, help="optional cap for quick experiments")
    args = ap.parse_args()

    df = pd.read_csv(args.csv).dropna(subset=["text", "label"]).drop_duplicates(subset=["text"])
    if "title" not in df:
        df["title"] = ""
    if args.max_rows:
        df = df.sample(min(args.max_rows, len(df)), random_state=42)
    df["content"] = df["title"].fillna("") + ". " + df["text"]
    y = (df["label"] == args.real_label).astype(int)
    print(f"{len(df)} articles, {y.mean():.0%} labelled REAL")

    X_train, X_test, y_train, y_test = train_test_split(df["content"], y, test_size=0.2, stratify=y, random_state=42)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    text_model = make_pipeline(
        TfidfVectorizer(max_features=100_000, ngram_range=(1, 2), sublinear_tf=True, stop_words="english"),
        LogisticRegression(max_iter=1000),
    )
    text_model.fit(X_train, y_train)
    pred = text_model.predict(X_test)
    print("\n== Text classifier (baseline) ==")
    print(classification_report(y_test, pred, target_names=["fake", "real"]))
    print(f"macro F1 {f1_score(y_test, pred, average='macro'):.3f} | FAKE recall {recall_score(y_test, pred, pos_label=0):.3f}")
    t0 = time.perf_counter()
    text_model.predict_proba(X_test.iloc[:200])
    print(f"Inference: {(time.perf_counter() - t0) / min(200, len(X_test)) * 1000:.1f} ms per article")
    joblib.dump(text_model, out / "baseline.joblib")

    style_model = make_pipeline_style()
    style_model.fit([features(t) for t in X_train], y_train)
    style_pred = style_model.predict([features(t) for t in X_test])
    print("\n== Stylometric classifier ==")
    print(f"features: {', '.join(FEATURE_NAMES)}")
    print(f"macro F1 {f1_score(y_test, style_pred, average='macro'):.3f}")
    joblib.dump(style_model, out / "stylometric.joblib")
    print(f"\nSaved models to {out}/. Point the API at them with MODEL_DIR (docker-compose mounts ml/artifacts).")


def make_pipeline_style():
    from sklearn.preprocessing import StandardScaler

    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))


if __name__ == "__main__":
    main()
