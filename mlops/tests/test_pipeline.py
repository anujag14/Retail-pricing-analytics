import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "monitor"))

import drift_check  # noqa: E402
import train_mlflow  # noqa: E402


def make_df(n=400, shift=0.0, seed=0):
    rng = np.random.default_rng(seed)
    sm = rng.choice(["Aldi", "Asda", "Tesco"], n)
    cat = rng.choice(["drinks", "home", "baby_products"], n)
    price = rng.gamma(2, 2, n) + np.where(sm == "Aldi", -1, 0) + np.where(cat == "home", 5, 0) + shift
    price = np.clip(price, 0.2, None)
    return pd.DataFrame({
        "supermarket": sm, "prices_(£)": price, "prices_unit_(£)": price / rng.uniform(1, 20, n),
        "unit": rng.choice(["unit", "kg"], n), "names": "x", "date": "2024-01-01", "category": cat,
        "own_brand": rng.choice([True, False], n), "year": 2024, "month": 1, "day": 1, "dayofweek": 0,
    })


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    d = tmp_path_factory.mktemp("run")
    csv = d / "data.csv"
    make_df().to_csv(csv, index=False)
    table, meta = train_mlflow.run(str(csv), str(d / "art"), tracking_uri=f"sqlite:///{d}/mlflow.db")
    return d / "art", table, meta


def test_training_logs_all_runs(trained):
    _, table, meta = trained
    assert len(table) == 8  # 4 models x 2 feature variants
    assert train_mlflow.UNIT_PRICE not in meta["features"]
    assert table["r2"].max() > 0.2


def test_api_predicts(trained, monkeypatch):
    art, _, _ = trained
    monkeypatch.setenv("MODEL_DIR", str(art))
    from fastapi.testclient import TestClient

    from api import main

    main._state.clear()
    client = TestClient(main.app)
    assert client.get("/health").json()["model_loaded"] is True
    r = client.post("/predict", json={"supermarket": "Aldi", "category": "home"})
    assert r.status_code == 200 and r.json()["predicted_price_gbp"] > 0
    unseen = client.post("/predict", json={"supermarket": "Lidl", "category": "home"}).json()
    assert "supermarket" in unseen["unseen_values"]


def test_drift_detected_only_when_shifted():
    ref = make_df(seed=1)
    assert drift_check.drift_report(ref, make_df(seed=2))["drifted_columns"] == []
    assert "prices_(£)" in drift_check.drift_report(ref, make_df(seed=3, shift=5))["drifted_columns"]
