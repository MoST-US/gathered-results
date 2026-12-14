"""Do request and token counts capture capacity consumption? Numbers for the ACM TAAS SCALE article
(Background, Section 2.2, and supplementary material S1).

Usage (from the repository root):
  python analysis/taas_units_analysis.py

Inputs:
  MIT_MST_results/                       per-iteration MoST results (pure profiles and mixtures)
  analysis/output/taas/pure_units.csv    one row per pure MoST search (from taas_rq_analysis.py)
  analysis/output/mix_frequentist.csv    mixture runs (from additivity_analysis.py / run_all.py)
Outputs (analysis/output/taas/):
  units_by_deployment.csv        per unit, deployment, regime and scope (pure / mix / all): dispersion of capacity
  units_summary.csv              median over the six deployment x regime combinations
  units_same_total_tokens.csv    pairs of pure profiles with total tokens within 10% and their capacity ratio
  units_fitted_weights.csv       fitted output-token weight per deployment and regime (input token = 1)
  units_corner_pair.csv          profiles 1-100_600-1000 and 600-1000_1-100 (same range of total tokens, 601-1,100):
                                 mean tokens, maximum throughput (and replicates) and ratios, per deployment and regime

Idea. If a counting unit u measured how much capacity a request consumes, the capacity of the deployment expressed
in u per minute, K_u(W) = T(W) * u(W), would be the same for every workload W, and a single limit in u per minute
(RPM, TPM, ...) would fit all workloads. For each unit we report, over the workloads of a deployment and regime:
  spread     max K / min K
  gsd        geometric standard deviation of K
  util_safe  median share of capacity used under the safe limit L = min K (never overloads any workload), in %
  over10     share of workloads overloaded by more than 10% under the limit L = median K, in %
  over_max   worst overload factor under L = median K
Tokens per request are the means recorded by the load generator (AVG_TOKENS_PER_REQUEST = input + output,
AVG_TOKENS_PER_RESPONSE = output), median over the TRUE iterations of a search. Input tokens are the GPT-2 token
count of the prompt (field gpt2_token_count of the request file, the count used to assign prompts to input intervals;
the same for every model); output tokens are the tokens generated as reported by vLLM (model tokenizer)
(MoST-US/MoST-experiment-environment: fmperf/loadgen/run.py, requests/convert_to_csv.py, generate_requests.py). T of a pure profile is the geometric
mean of its replicates (as in taas_rq_analysis.py); T of a mixture parameterisation is the median of its runs.
CU: mean capacity units per request under the additive model, c = T_max / T for pure profiles (exact by construction)
and Sigma / H for mixtures (H = harmonic prediction). Fitted weights and CU use only the pure profiles, so the
mixtures are an out-of-sample test for every unit.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "analysis" / "output" / "taas"
MODELS = {
    "deepseek-ai_DeepSeek-R1-Distill-Qwen-7B-A40-1gpus": "DeepSeek",
    "google_gemma-7b-A40-1gpus": "Gemma",
    "meta-llama_Llama-3.1-8B-Instruct-A40-1gpus": "Llama",
}
UNITS = [
    "Requests (RPM)",
    "Input tokens",
    "Output tokens",
    "Total tokens (TPM)",
    "Weighted tokens, w_out=2 (VTC)",
    "Weighted tokens, fitted",
    "Capacity units (CU)",
]


def load_iterations():
    sys.path.insert(0, str(ROOT))
    import MergeAllCsv

    cols, rows, _ = MergeAllCsv.merge_all_csv(root=str(ROOT / "MIT_MST_results"), source_column="RESULTS_SOURCE")
    d = pd.DataFrame(rows, columns=cols)
    for c in ["AVG_TOKENS_PER_REQUEST", "AVG_TOKENS_PER_RESPONSE"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["model"] = d.RESULTS_SOURCE.map(MODELS)
    d["out"] = d.AVG_TOKENS_PER_RESPONSE
    d["in"] = d.AVG_TOKENS_PER_REQUEST - d.AVG_TOKENS_PER_RESPONSE
    return d[d.EVALUATION.astype(str).str.upper().eq("TRUE")]


def workloads(d):
    pu = pd.read_csv(OUT / "pure_units.csv")
    T = pu.assign(l=np.log(pu["lt"])).groupby(["model", "kind", "IDENTIFIER"]).l.mean().pipe(np.exp).rename("T")
    p = d[~d.EXPERIMENT_NAME.str.contains("MIX")].copy()
    p["kind"] = p.EXPERIMENT_NAME.str.extract(r"Experiment_(M[IS]T)")[0]
    tok = p.groupby(["model", "kind", "IDENTIFIER"])[["in", "out"]].median()
    P = T.reset_index().merge(tok.reset_index(), on=["model", "kind", "IDENTIFIER"])
    P["Sigma"] = P.groupby(["model", "kind"])["T"].transform("max")
    P["cbar"] = P.Sigma / P["T"]
    P["src"] = "pure"

    m = pd.read_csv(ROOT / "analysis" / "output" / "mix_frequentist.csv")
    m = m[m.n_comp > 1].copy()  # drop the single-profile control run
    m[["RESULTS_SOURCE", "EXPERIMENT_NAME", "IDENTIFIER"]] = m.unit.str.split("|", expand=True)
    mt = d[d.EXPERIMENT_NAME.str.contains("MIX")].groupby(["RESULTS_SOURCE", "EXPERIMENT_NAME", "IDENTIFIER"])[["in", "out"]]
    m = m.merge(mt.median().reset_index(), on=["RESULTS_SOURCE", "EXPERIMENT_NAME", "IDENTIFIER"], how="left")
    m["model"] = m.RESULTS_SOURCE.map(MODELS)
    m = m.merge(P.groupby(["model", "kind"]).Sigma.first().reset_index(), on=["model", "kind"])
    m["cbar"] = m.Sigma / m.H
    m = (
        m.groupby(["model", "kind", "design"], as_index=False)
        .agg(T=("c_obs", "median"), cbar=("cbar", "first"), **{"in": ("in", "median")}, out=("out", "median"))
        .rename(columns={"design": "IDENTIFIER"})
    )
    m["src"] = "mix"
    cols = ["model", "kind", "src", "IDENTIFIER", "T", "in", "out", "cbar"]
    return P[cols], m[cols]


def fit_output_weight(g):
    """Output-token weight b (input token = 1) that minimises the dispersion of log(T * (in + b * out))."""
    f = lambda lb: np.var(np.log(g["T"] * (g["in"] + np.exp(lb[0]) * g["out"])))
    return float(np.exp(minimize(f, [0.0], method="Nelder-Mead").x[0]))


def unit_values(r, b):
    return [1.0, r["in"], r["out"], r["in"] + r["out"], r["in"] + 2 * r["out"], r["in"] + b * r["out"], r["cbar"]]


def summary(x):
    k = x.K.values
    lo, med = k.min(), np.median(k)
    return pd.Series(
        dict(
            n=len(k),
            spread=k.max() / lo,
            gsd=np.exp(np.std(np.log(k))),
            util_safe=100 * np.median(lo / k),
            over10=100 * np.mean(med / k > 1.10),
            over_max=med / lo,
        )
    )


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    P, M = workloads(load_iterations())
    W = pd.concat([P, M]).dropna()
    B = {k: fit_output_weight(g) for k, g in P.groupby(["model", "kind"])}
    pd.Series(B, name="w_out").rename_axis(["model", "kind"]).reset_index().to_csv(OUT / "units_fitted_weights.csv", index=False)

    rows = []
    for (mo, k), g in W.groupby(["model", "kind"]):
        for _, r in g.iterrows():
            for u, v in zip(UNITS, unit_values(r, B[(mo, k)])):
                rows.append(dict(model=mo, kind=k, src=r.src, unit=u, K=r["T"] * v))
    K = pd.DataFrame(rows)
    res = []
    for scope, sel in [("pure", K.src == "pure"), ("mix", K.src == "mix"), ("all", K.src.notna())]:
        s = K[sel].groupby(["unit", "model", "kind"]).apply(summary, include_groups=False).reset_index()
        s.insert(0, "scope", scope)
        res.append(s)
    R = pd.concat(res)
    R.to_csv(OUT / "units_by_deployment.csv", index=False)
    S = R.groupby(["scope", "unit"])[["spread", "gsd", "util_safe", "over10", "over_max"]].median()
    rng = R.groupby(["scope", "unit"]).spread.agg(spread_min="min", spread_max="max")
    S = S.join(rng).reset_index()
    S.to_csv(OUT / "units_summary.csv", index=False)

    pairs = []
    for (mo, k), g in P.groupby(["model", "kind"]):
        g = g.reset_index(drop=True)
        tt = (g["in"] + g["out"]).values
        for i in range(len(g)):
            for j in range(i + 1, len(g)):
                if abs(tt[i] - tt[j]) / ((tt[i] + tt[j]) / 2) <= 0.10:
                    hi, lo = max(g["T"][i], g["T"][j]), min(g["T"][i], g["T"][j])
                    pairs.append(dict(model=mo, kind=k, a=g.IDENTIFIER[i], b=g.IDENTIFIER[j], tokens_a=tt[i], tokens_b=tt[j], ratio=hi / lo))
    pairs = pd.DataFrame(pairs)
    pairs.to_csv(OUT / "units_same_total_tokens.csv", index=False)

    # The two off-diagonal corner profiles span the same range of total tokens by construction (601-1,100)
    A, Bp = "1-100_600-1000", "600-1000_1-100"
    pu = pd.read_csv(OUT / "pure_units.csv")
    reps = pu.groupby(["model", "kind", "IDENTIFIER"])["lt"].agg(lambda x: " ".join(str(int(v)) for v in x))
    Pi = P.set_index(["model", "kind", "IDENTIFIER"])
    corner = []
    for mo, k in sorted({(a, b) for a, b, _ in Pi.index}):
        ra, rb = Pi.loc[(mo, k, A)], Pi.loc[(mo, k, Bp)]
        corner.append(dict(model=mo, kind=k,
                           a_in=ra["in"], a_out=ra["out"], a_T=ra["T"], a_reps=reps[(mo, k, A)],
                           b_in=rb["in"], b_out=rb["out"], b_T=rb["T"], b_reps=reps[(mo, k, Bp)],
                           T_ratio=rb["T"] / ra["T"],
                           tpm_ratio=rb["T"] * (rb["in"] + rb["out"]) / (ra["T"] * (ra["in"] + ra["out"]))))
    corner = pd.DataFrame(corner)
    corner.to_csv(OUT / "units_corner_pair.csv", index=False)

    pd.set_option("display.width", 250)
    print("Fitted output-token weight (input = 1):", {f"{a}/{b}": round(v, 1) for (a, b), v in B.items()})
    for scope in ["pure", "mix"]:
        print(f"\n== {scope}: median over the six deployment x regime combinations ==")
        print(S[S.scope == scope].set_index("unit").reindex(UNITS).drop(columns="scope").round(2))
    print("\nCorner pair (same range of total tokens):")
    print(corner.round(2).to_string(index=False))
    print(f"\nPure profiles with total tokens within 10%: {len(pairs)} pairs; capacity ratio median "
          f"{pairs.ratio.median():.2f}, max {pairs.ratio.max():.2f}")


if __name__ == "__main__":
    main()
