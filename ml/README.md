# ML (offline work, not deployed)

Training and evaluation live here so the API image stays small.
Datasets and trained weights are **git-ignored**; share them through a drive or Git LFS.

## Without any training
The API starts with a **tiny demo model** (`backend/app/ml/demo_data.py`, 50 sentences) so a fresh clone works.
It is not accurate. `/health` reports `model_version: demo-bootstrap` while it is active.

## Train the baseline (do this first)
1. Download WELFake from Kaggle into `ml/data/` (and LIAR for NFR-ML-02).
2. `pip install -r ../backend/requirements.txt pandas`
3. `python train_baseline.py --csv data/WELFake_Dataset.csv --real-label 1`
   Check a few rows of each class first: the label meaning in WELFake is disputed (see the script docstring).
4. This writes `artifacts/baseline.joblib` and `artifacts/stylometric.joblib`. docker-compose mounts
   `ml/artifacts` at `/models` (`MODEL_DIR`), so restart the api and worker to use them.

The baseline's word explanations are exact for a linear model, so the UI highlights work without SHAP.

## Fine-tune RoBERTa (then benchmark)
1. Use a GPU machine (Colab works): `python finetune_roberta.py --csv data/WELFake_Dataset.csv --out artifacts/roberta`
2. Put the folder in `ml/artifacts/roberta` and build the API with the ML packages:
   `docker compose build --build-arg INSTALL_ML=true api worker`
3. The API prefers `artifacts/roberta` over the baseline automatically. Measure CPU latency against
   NFR-P-01 (2.0 s) and the SHAP time against NFR-P-03; if too slow, try `distilroberta-base` or quantization (risk I-03).

## Evaluate
`cd backend && python ../ml/evaluate.py --csv ../ml/data/liar.csv` and record the numbers in `docs/model-card.md`.
