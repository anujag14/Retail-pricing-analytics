"""Data drift check between a reference dataset and a new batch.

Numeric columns: two-sample Kolmogorov-Smirnov test. Category columns: Population Stability
Index (PSI; above 0.2 is the usual rule of thumb for a meaningful shift).

Usage:  python mlops/monitor/drift_check.py --reference ref.csv --current new.csv [--fail-on-drift]
"""
import argparse
import json
import sys

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

NUMERIC = ["prices_(£)", "prices_unit_(£)"]
CATEGORICAL = ["supermarket", "category", "unit", "own_brand"]


def psi(ref, cur, eps=1e-4):
    cats = sorted(set(ref.astype(str)) | set(cur.astype(str)))
    r = ref.astype(str).value_counts(normalize=True).reindex(cats, fill_value=0) + eps
    c = cur.astype(str).value_counts(normalize=True).reindex(cats, fill_value=0) + eps
    return float(((c - r) * np.log(c / r)).sum())


def drift_report(ref, cur, p_threshold=0.05, psi_threshold=0.2):
    out = {}
    for col in NUMERIC:
        if col in ref and col in cur:
            stat, p = ks_2samp(ref[col].dropna(), cur[col].dropna())
            out[col] = {"test": "ks", "statistic": round(float(stat), 4), "p_value": round(float(p), 6),
                        "drift": bool(p < p_threshold)}
    for col in CATEGORICAL:
        if col in ref and col in cur:
            v = psi(ref[col], cur[col])
            out[col] = {"test": "psi", "psi": round(v, 4), "drift": bool(v > psi_threshold)}
    flagged = [k for k, v in out.items() if v["drift"]]
    return {"columns": out, "drifted_columns": flagged, "share_drifted": round(len(flagged) / max(len(out), 1), 3)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", required=True)
    ap.add_argument("--current", required=True)
    ap.add_argument("--fail-on-drift", action="store_true")
    a = ap.parse_args()
    rep = drift_report(pd.read_csv(a.reference), pd.read_csv(a.current))
    print(json.dumps(rep, indent=2))
    if a.fail_on_drift and rep["drifted_columns"]:
        sys.exit(1)
