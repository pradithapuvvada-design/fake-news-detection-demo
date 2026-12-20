"""Evaluate the model the API would load on any labelled CSV (e.g. LIAR converted to text,label) - NFR-ML-02.

Usage (from backend/):  python ../ml/evaluate.py --csv ../ml/data/liar.csv --real-label 1

Reports accuracy, macro F1 and FAKE recall, so domain shift (WELFake -> LIAR) is documented in the model card.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import classification_report

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.ml.classifier import get_classifier  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--real-label", type=int, default=1)
    ap.add_argument("--max-rows", type=int, default=2000)
    args = ap.parse_args()
    df = pd.read_csv(args.csv).dropna(subset=["text", "label"]).head(args.max_rows)
    clf = get_classifier()
    pred = [int(clf.predict_real(t) >= 0.5) for t in df["text"]]
    y = (df["label"] == args.real_label).astype(int)
    print(f"Model: {clf.version}")
    print(classification_report(y, pred, target_names=["fake", "real"]))


if __name__ == "__main__":
    main()
