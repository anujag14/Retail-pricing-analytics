"""FastAPI service: predict a supermarket product price and explain it.

Run:  uvicorn api.main:app --app-dir mlops --reload   (after train_mlflow.py has written model_artifacts/)
"""
import json
import os

import pandas as pd
import xgboost as xgb
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

CATS = ["supermarket", "category", "unit", "own_brand"]
app = FastAPI(title="Retail price prediction API", version="1.0.0")
_state = {}


def art_dir():
    return os.environ.get("MODEL_DIR", os.path.join(os.path.dirname(__file__), "..", "model_artifacts"))


def get_state():
    if not _state:
        d = art_dir()
        try:
            model = xgb.XGBRegressor()
            model.load_model(os.path.join(d, "model.json"))
            _state["model"] = model
            _state["enc"] = json.load(open(os.path.join(d, "encoder.json")))
            _state["meta"] = json.load(open(os.path.join(d, "meta.json")))
        except FileNotFoundError:
            raise HTTPException(503, "Model artifacts not found. Run mlops/train_mlflow.py first.")
    return _state


class Listing(BaseModel):
    supermarket: str
    category: str
    unit: str = "unit"
    own_brand: bool = False


@app.get("/health")
def health():
    try:
        s = get_state()
        return {"status": "ok", "model_loaded": True, "mlflow_run_id": s["meta"]["mlflow_run_id"]}
    except HTTPException:
        return {"status": "ok", "model_loaded": False}


@app.get("/model/info")
def model_info():
    m = get_state()["meta"]
    return {"features": m["features"], "metrics": m["metrics"], "mean_abs_shap": m["shap_mean_abs"],
            "n_train": m["n_train"], "n_test": m["n_test"]}


@app.post("/predict")
def predict(item: Listing):
    s = get_state()
    row = item.model_dump()
    unseen = [c for c in CATS if str(row[c]) not in s["enc"]["maps"].get(c, {})]
    enc = {c: s["enc"]["maps"][c].get(str(row[c]), s["enc"]["global_mean"]) for c in CATS if c in s["enc"]["maps"]}
    feats = s["meta"]["features"]
    X = pd.DataFrame([{f: enc.get(f, 0.0) for f in feats}])[feats]
    price = float(s["model"].predict(X)[0])
    contribs = s["model"].get_booster().predict(xgb.DMatrix(X), pred_contribs=True)[0]
    return {
        "predicted_price_gbp": round(price, 2),
        "feature_contributions_gbp": {f: round(float(c), 3) for f, c in zip(feats, contribs[:-1])},
        "unseen_values": unseen,
        "note": "Trained on a small sample; expect wide error bands (see /model/info).",
    }
