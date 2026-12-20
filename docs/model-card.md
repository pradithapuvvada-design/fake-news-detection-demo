# Model card (fill in after training)

| Item | Value |
|---|---|
| Model version (`/health`) | |
| Text classifier | baseline TF-IDF + logistic regression / RoBERTa (`roberta-base`, max length ...) |
| Stylometric model | logistic regression on 8 style features (`app/ml/stylometric.py`) |
| Ensemble weights, uncertainty band | 0.60 / 0.25 / 0.15; 40 to 60 (TBD-03) |
| Training data | WELFake (version, rows after de-duplication, label mapping used) |
| Split | 80/20 stratified, seed 42 |
| Training date and commit | |

## Results (NFR-ML-01, NFR-ML-02)

| Dataset | Accuracy | Macro F1 | FAKE recall | Notes |
|---|---|---|---|---|
| WELFake test split | | | | target: F1 >= 0.85, recall >= 0.85 |
| LIAR (domain shift) | | | | no target; documents generalisation |

## Speed (NFR-P-01, NFR-P-03)

CPU model and cores: ... | Verdict p95: ... s (target 2.0) | SHAP for 1,000 words: ... s (target 10)

## Limits and bias

- Trained on English news from specific years and sources; may not transfer to other topics, regions or time periods (risk I-04).
- Learns writing style as much as truth: sober false stories can look credible, sensational true stories can look misleading.
- Scores are probabilities, not fact-checks. The UI and PDF say so.
- Licences of datasets and base models: ...
