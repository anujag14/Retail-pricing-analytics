"""Train the retail price models and track every run with MLflow.

Uses the same recipe as notebooks/ml_models.ipynb: category columns are target-encoded
(fitted on the training split only), then the top 7 features by correlation are kept.
Each model is run twice: with all features, and without prices_unit_(£). The unit price
is derived from the price itself, so the second variant is the honest one for predicting
a price, and it is the one saved for the API.

Usage:  python mlops/train_mlflow.py --data samples/cleaned_data_sample.csv
"""
import argparse
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import mlflow  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import xgboost as xgb  # noqa: E402
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor  # noqa: E402
from sklearn.linear_model import LinearRegression  # noqa: E402
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score  # noqa: E402
from sklearn.model_selection import train_test_split  # noqa: E402

TARGET = "prices_(£)"
UNIT_PRICE = "prices_unit_(£)"
CATS = ["supermarket", "category", "unit", "own_brand"]


def load_xy(path):
    d = pd.read_csv(path).drop(columns=["names", "date"], errors="ignore").dropna(subset=[TARGET])
    return d.drop(columns=[TARGET]), d[TARGET]


def fit_encoder(X, y):
    maps = {c: y.groupby(X[c].astype(str)).mean().to_dict() for c in CATS if c in X}
    return {"global_mean": float(y.mean()), "maps": maps}


def apply_encoder(X, enc):
    X = X.copy()
    for c, m in enc["maps"].items():
        X[c] = X[c].astype(str).map(m).fillna(enc["global_mean"])
    return X


def select_features(X, y, k=7, drop=()):
    X = X.drop(columns=list(drop), errors="ignore")
    X = X.loc[:, X.nunique() > 1]
    corr = X.assign(target=y).corr()["target"].abs().drop("target").fillna(0)
    return list(corr.sort_values(ascending=False).index[:k])


def make_models():
    return {
        "Linear Regression": LinearRegression(),
        "Random Forest": RandomForestRegressor(n_estimators=50, max_depth=10, n_jobs=-1, random_state=42),
        "Gradient Boosting": GradientBoostingRegressor(n_estimators=50, random_state=42),
        "XGBoost": xgb.XGBRegressor(
            n_estimators=100, max_depth=6, learning_rate=0.1, n_jobs=-1, random_state=42, verbosity=0
        ),
    }


def shap_importance(model, X):
    """Mean |SHAP value| per feature, from XGBoost's built-in exact tree SHAP."""
    contribs = model.get_booster().predict(xgb.DMatrix(X), pred_contribs=True)[:, :-1]
    return pd.Series(np.abs(contribs).mean(axis=0), index=X.columns).sort_values(ascending=False)


def run(data, out_dir, experiment="retail-pricing", tracking_uri="sqlite:///mlflow.db"):
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment)
    os.makedirs(out_dir, exist_ok=True)

    X, y = load_xy(data)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42)
    enc = fit_encoder(Xtr, ytr)
    Etr, Ete = apply_encoder(Xtr, enc), apply_encoder(Xte, enc)

    rows, shipped = [], None
    for variant, drop in {"all_features": (), "without_unit_price": (UNIT_PRICE,)}.items():
        feats = select_features(Etr, ytr, drop=drop)
        for name, model in make_models().items():
            with mlflow.start_run(run_name=f"{name} | {variant}") as run_:
                model.fit(Etr[feats], ytr)
                pred = model.predict(Ete[feats])
                metrics = {
                    "mae": float(mean_absolute_error(yte, pred)),
                    "rmse": float(np.sqrt(mean_squared_error(yte, pred))),
                    "r2": float(r2_score(yte, pred)),
                }
                mlflow.log_params(
                    {"model": name, "variant": variant, "features": ",".join(feats),
                     "n_train": len(Xtr), "n_test": len(Xte)}
                )
                mlflow.log_metrics(metrics)
                rows.append({"model": name, "variant": variant, **metrics})
                if name == "XGBoost" and variant == "without_unit_price":
                    shipped = (model, feats, metrics, run_.info.run_id)

    model, feats, metrics, run_id = shipped
    imp = shap_importance(model, Ete[feats])
    model.save_model(os.path.join(out_dir, "model.json"))
    json.dump(enc, open(os.path.join(out_dir, "encoder.json"), "w"))
    meta = {"features": feats, "metrics": metrics, "mlflow_run_id": run_id,
            "shap_mean_abs": imp.to_dict(), "n_train": len(Xtr), "n_test": len(Xte)}
    json.dump(meta, open(os.path.join(out_dir, "meta.json"), "w"), indent=2)
    pd.DataFrame(rows).sort_values(["variant", "r2"], ascending=[True, False]).to_csv(
        os.path.join(out_dir, "results.csv"), index=False)
    ax = imp.sort_values().plot.barh(color="#1A3A5C")
    ax.set_xlabel("Mean |SHAP value| (£)")
    ax.set_title("XGBoost feature importance (no unit price)")
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, "shap_importance.png"), dpi=120)
    plt.close()
    with mlflow.start_run(run_id=run_id):
        mlflow.log_artifacts(out_dir)
    return pd.DataFrame(rows), meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out-dir", default="mlops/model_artifacts")
    ap.add_argument("--tracking-uri", default="sqlite:///mlflow.db")
    a = ap.parse_args()
    table, meta = run(a.data, a.out_dir, tracking_uri=a.tracking_uri)
    print(table.round(3).to_string(index=False))
    print("Shipped model features:", meta["features"])
    print("Mean |SHAP|:", {k: round(v, 3) for k, v in meta["shap_mean_abs"].items()})
