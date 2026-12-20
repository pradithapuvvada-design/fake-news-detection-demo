"""Fine-tune RoBERTa for REAL/FAKE classification. Run on a GPU machine (Colab or the lab server), not in Docker.

Usage:  python finetune_roberta.py --csv data/WELFake_Dataset.csv --out artifacts/roberta --real-label 1

The output folder is what the API loads: copy it to <model_dir>/roberta (docker-compose mounts ml/artifacts).
The label mapping is saved in the model config as {"FAKE": 0, "REAL": 1}; the API reads the REAL index from it.
Needs: pip install -r ../backend/requirements-ml.txt pandas scikit-learn
"""
import argparse

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import f1_score
from sklearn.model_selection import train_test_split
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    Trainer,
    TrainingArguments,
)


class Encoded(torch.utils.data.Dataset):
    def __init__(self, enc, labels):
        self.enc, self.labels = enc, list(labels)

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, i):
        item = {k: v[i] for k, v in self.enc.items()}
        item["labels"] = int(self.labels[i])
        return item


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", default="artifacts/roberta")
    ap.add_argument("--base", default="roberta-base")
    ap.add_argument("--real-label", type=int, default=1)
    ap.add_argument("--max-rows", type=int, default=20000, help="subsample for a first run (CPU/Colab)")
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--max-length", type=int, default=256)
    args = ap.parse_args()

    df = pd.read_csv(args.csv).dropna(subset=["text", "label"]).drop_duplicates(subset=["text"])
    df["content"] = df.get("title", "").fillna("") + ". " + df["text"]
    df = df.sample(min(args.max_rows, len(df)), random_state=42)
    y = (df["label"] == args.real_label).astype(int)
    X_train, X_test, y_train, y_test = train_test_split(df["content"], y, test_size=0.2, stratify=y, random_state=42)

    tok = AutoTokenizer.from_pretrained(args.base)
    enc = lambda texts: tok(list(texts), truncation=True, max_length=args.max_length)  # noqa: E731
    model = AutoModelForSequenceClassification.from_pretrained(
        args.base, num_labels=2, id2label={0: "FAKE", 1: "REAL"}, label2id={"FAKE": 0, "REAL": 1}
    )

    def metrics(p):
        pred = np.argmax(p.predictions, axis=1)
        return {"macro_f1": f1_score(p.label_ids, pred, average="macro")}

    trainer = Trainer(
        model=model,
        args=TrainingArguments(args.out, num_train_epochs=args.epochs, per_device_train_batch_size=16,
                               per_device_eval_batch_size=32, learning_rate=2e-5, eval_strategy="epoch",
                               save_strategy="no", report_to=[], seed=42, fp16=torch.cuda.is_available()),
        train_dataset=Encoded(enc(X_train), y_train),
        eval_dataset=Encoded(enc(X_test), y_test),
        data_collator=DataCollatorWithPadding(tok),
        compute_metrics=metrics,
    )  # fmt: skip
    trainer.train()
    print(trainer.evaluate())
    trainer.save_model(args.out)
    tok.save_pretrained(args.out)
    print(f"Saved to {args.out}. Copy it to <model_dir>/roberta. Then benchmark CPU latency (TBD-02, NFR-P-01).")


if __name__ == "__main__":
    main()
