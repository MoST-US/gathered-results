"""Token-cost baselines of RQ3 in the ACM TAAS SCALE article (columns Output and Affine of Table tab:rq3).

Usage (from the repository root):  python analysis/taas_token_costs.py
Input:  analysis/output/units.pkl (from additivity_analysis.py)
Output: analysis/output/taas/rq3_token_costs.csv

Costs are fitted per deployment and regime on the 20 pure profiles, with y(p) = 1/T(p), T(p) the geometric mean of the
bracket midpoints of its replicates, and x_in, x_out the midpoints of the token intervals:
  output  c(p) = b * x_out, least squares on log c (b = geometric mean of y / x_out)
  affine  c(p) = b0 + b_in * x_in + b_out * x_out, least squares on the relative error c / y - 1
The article uses the rows `served`: the proportions actually served (`props`), as for capacity units. The rows `nominal`
use the target proportions (`design`), as earlier drafts did; the script of those drafts was lost, and this
specification reproduced their values (Output exactly, Affine within 0.1 points).
"""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "output"


def features(cell):
    return np.array([1.0, *(np.mean([int(v) for v in part.split("-")]) for part in cell.split("_"))])


def fit(pure):
    models = {}
    for key, g in pure.groupby(["model", "kind"]):
        y = 1 / np.exp(np.log(g.c_hat).groupby(g.cell).mean())
        X = np.array([features(c) for c in y.index])
        y = y.values
        output = np.array([0.0, 0.0, np.exp(np.mean(np.log(y / X[:, 2])))])
        affine = np.linalg.lstsq(X / y[:, None], np.ones(len(y)), rcond=None)[0]
        models[key] = {"output": output, "affine": affine, "cu": dict(zip(np.exp(np.log(g.c_hat).groupby(g.cell).mean()).index, y))}
    return models


def main():
    units = pd.read_pickle(OUT / "units.pkl")
    models = fit(units[~units.is_mix])
    mixes = units[units.is_mix]
    mixes = mixes[mixes.props.apply(len) > 1]  # drop the single-profile control run
    rows = []
    for r in mixes.itertuples():
        m = models[(r.model, r.kind)]
        for basis, shares in [("nominal", r.design), ("served", r.props)]:
            total = sum(shares.values())
            cost = {"cu": sum(p * m["cu"][c] for c, p in shares.items()) / total}
            for name in ["output", "affine"]:
                cost[name] = sum(p * features(c) @ m[name] for c, p in shares.items())
            rows += [dict(model=r.model, kind=r.kind, proportions=basis, cost=k, err=abs(r.c_hat * v - 1)) for k, v in cost.items()]
    e = pd.DataFrame(rows)
    e = pd.concat([e, e.assign(model="All"), e.assign(model="All", kind="All")])
    t = e.groupby(["proportions", "cost", "kind", "model"]).err.agg(
        runs="size", median=lambda x: 100 * x.median(), le10=lambda x: 100 * (x <= 0.10).mean()).reset_index()
    (OUT / "taas").mkdir(parents=True, exist_ok=True)
    t.to_csv(OUT / "taas" / "rq3_token_costs.csv", index=False)
    print(t.to_string(index=False, float_format=lambda x: "%.2f" % x))


if __name__ == "__main__":
    main()
