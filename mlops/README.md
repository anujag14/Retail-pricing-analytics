# MLOps layer for the retail pricing model

This folder wraps the price-prediction work from notebooks/ml_models.ipynb in a reproducible, tracked and tested pipeline. It does not change the Streamlit app.

| File | What it does |
| --- | --- |
| train_mlflow.py | Trains Linear Regression, Random Forest, Gradient Boosting and XGBoost, logs every run (parameters, MAE, RMSE, R2) to MLflow, and saves the XGBoost model, its encoder and SHAP importance |
| api/main.py | FastAPI service: /health, /model/info and /predict (price estimate plus per-feature SHAP contributions) |
| monitor/drift_check.py | Compares a new batch of listings with the reference data: KS test for numeric columns, PSI for category columns |
| tests/test_pipeline.py | pytest checks for training, the API and drift detection, run on synthetic data |
| ../.github/workflows/mlops-ci.yml | GitHub Actions: lint, tests, training on the sample data, API smoke test, drift check |

## Run it

```bash
pip install -r mlops/requirements.txt
python mlops/train_mlflow.py --data samples/cleaned_data_sample.csv
mlflow ui --backend-store-uri sqlite:///mlflow.db
uvicorn api.main:app --app-dir mlops
```

## What the tracked runs showed

CI run #2, 2,000-row sample (1,600 train, 400 test), R2 on the held-out listings:

| Model | With unit price | Without unit price |
| --- | --- | --- |
| XGBoost | 0.41 | 0.06 |
| Random Forest | 0.35 | 0.06 |
| Gradient Boosting | 0.27 | 0.06 |
| Linear Regression | 0.06 | 0.05 |

Most of the apparent accuracy came from the unit-price feature, which is calculated from the price itself. Without it the models explain very little on this sample. The notebook's higher R2 was trained on a different 3,000-row sample and has not been re-checked against this finding.


## Two honest design choices

1. **Every model is run with and without prices_unit_(£).** The unit price is the price divided by pack size, so it is derived from the value being predicted. The version without it is the one the API uses, because that feature would not be known when pricing a new product. The tracked runs show how much the score depends on it.
2. **Small data.** The repo holds a 2,000-row sample, and the original notebook trained on a random 3,000-row sample of the cleaned data. Numbers from this pipeline will differ from the notebook and should be read as a working pipeline, not as a production-grade price model.

## What this is and is not

This shows experiment tracking, model serving, automated tests and drift checks on a real project. It is not a production deployment: there is no hosting, model registry or scheduled monitoring yet.
