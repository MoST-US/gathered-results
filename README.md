# Replication package of the SCALE article

Measurements, analysis scripts and results of the article *SCALE: System Capacity Abstraction for
LLMaaS Engineering*, by Matthew Bwye, José Antonio Parejo, Carlos Müller and Antonio Ruiz-Cortés
(submitted to ACM Transactions on Autonomous and Adaptive Systems).

SCALE turns the capacity of an LLM deployment into a budget and a cost per type of request. The
article evaluates it with three research questions:

- **RQ1, repeatability.** Do repeated MoST searches give the same maximum throughput?
- **RQ2, transferability.** Are the relative costs of the requests the same in other deployments?
- **RQ3, accuracy.** How well is the maximum throughput of a mixture predicted from those of its
  profiles, and does the corrected capacity avoid overestimating mixtures not used to derive it?

## Contents

| Path | What it holds |
| --- | --- |
| `MIT_MST_results/` | Measurements: one folder per deployment, experiment, profile or mixture, and iteration. Each iteration has a `results.csv` (summary and verdict); most also have a `results_from_json.csv` (one row per request) |
| `analysis/` | Scripts (described in `analysis/README.md`), and their results in `analysis/output/` |
| `docs/` | Web report of the mixture analysis; open `docs/index.html`, also offline |

The three deployments are DeepSeek-R1-Distill-Qwen-7B, Gemma-7B and Llama-3.1-8B-Instruct, each
served with vLLM 0.23.0 on one NVIDIA A40 GPU.

| Measured | Amount |
| --- | --- |
| Single profiles | 60 (20 per deployment), 360 searches |
| Mixtures | 297 searches, 112 parameterisations, 79 designs |
| Verdicts | 7,944, including those of the excluded searches |

### Names used in the files

The files keep the names of earlier work, which differ from those of the article:

| In the files | In the article |
| --- | --- |
| `MST` | Sustainable regime, *S* (30-minute window) |
| `MIT` | Instantaneous regime, *I* (2-minute window) |
| Cell or class, e.g. `1-100_600-1000` | Workload profile: input and output token intervals |
| Mix, e.g. `1-100_1-100@0.5 + ...` | Mixture: profiles and their proportions of requests |
| `lt`, `sf` | Bounds of the final bracket, λ_lo and λ_hi |
| `c_obs` | Observed maximum throughput of a mixture, T_obs |
| `H` | Maximum throughput predicted from the measured costs, T_exp (harmonic mean) |
| `A` | Arithmetic mean of the maximum throughputs of the profiles |

## Reproducing the results

The scripts need Python 3.12 or later. The published results were produced with Python 3.14 and the
versions in `analysis/requirements.txt`. Run from the root of the repository:

```bash
python -m venv .venv
. .venv/bin/activate                      # Windows: .venv\Scripts\activate
python -m pip install -r analysis/requirements.txt

python analysis/run_all.py                # mixtures, burst factor and Bayesian model (15-30 min)
python analysis/taas_rq_analysis.py       # RQ1, RQ2 and arithmetic mean of RQ3
python analysis/taas_token_costs.py       # token costs of RQ3
python analysis/taas_units_analysis.py    # token counts and capacity (Appendix A)
```

Keep this order: each script reads files written by the previous ones. They only need the
`results.csv` files, not the request-level ones.

For a quick check without the Bayesian model, use `python analysis/run_all.py --skip-bayes`, which
takes about a minute. It overwrites `analysis/output/results.json` without the Bayesian results.

On Windows, create the virtual environment in a short path, such as `C:\venvs\scale`, because `pip`
fails on long paths.

### Where each result of the article comes from

| Article | File in `analysis/output/` |
| --- | --- |
| Table 3 (RQ1) | `taas/rq1_repeatability.csv` |
| Table 4 (RQ2) | `taas/rq2_transfer.csv` |
| Table 5 (RQ3), measured costs and arithmetic mean | `taas/rq3_request_count.csv` |
| Table 5 (RQ3), output-token and affine costs | `taas/rq3_token_costs.csv`, rows `served` |
| Table 5 (RQ3), correction factor and coverage | Derived from `mix_frequentist.csv`, as explained below |
| Exponent *q*, comparison of laws, equivalence tests and burst factor (RQ3) | `results.json` |
| Table 6 (Appendix A) | `taas/units_corner_pair.csv` |
| Table 7 (Appendix A) | `taas/units_summary.csv` |

**Correction factor and coverage.** In `mix_frequentist.csv`, leave out the row with `n_comp` = 1 and
take the median of `c_obs / H` over the runs of each parameterisation (`label`). For each deployment
and regime, κ is the smallest of these medians. For the coverage, recompute κ without each set of
profiles (`comps`) in turn. A left-out parameterisation is covered if its median is at least that κ.
This gives 102 of 112.

## Main results

| | Result |
| --- | --- |
| RQ1 | The median difference between replicates is 0 % in both regimes, below the width of the final bracket (3.2 % *I*, 2.7 % *S*) |
| RQ2 | The order of the costs is almost the same in the three models (Kendall's W of 0.999 *I*, 0.993 *S*). Their magnitudes do not transfer in general |
| RQ3, prediction | Median error of 6.9 % with the measured costs, 9.9 % with affine token costs, 13.2 % with output tokens and 46.2 % with the arithmetic mean |
| RQ3, corrected capacity | It does not overestimate 102 of the 112 left-out parameterisations (91 %). It keeps 74–89 % of the nominal capacity in *I* and 54–73 % in *S* |
| Composition law | Power-mean exponent q = −0.95 (95 % CrI −1.02 to −0.88), close to the harmonic mean (−1) |
| Burst factor | Median of 3.49 over the 60 profiles; the smallest of each deployment is 2.99–3.21 |

## Data processing

- **Bounds of a search.** The lower bound is the highest rate that passed. The upper bound is the last
  rate that failed twice in a row, as in MoST. `analysis/brackets.py` rebuilds both from all the verdicts,
  because the exported `LARGEST_TRUE` and `SMALLEST_FALSE` leave out the last run of most searches,
  and `SMALLEST_FALSE` can hold a failure that was not confirmed.
- **Rate of the last run.** In the 84 searches stopped by the limit of 15 runs, the last run is stored
  with the rate `LARGEST_TRUE` instead of the rate that was sent. `brackets.py` restores it.
- **Raw files.** None of these corrections changes the files in `MIT_MST_results/`.
- **Repeated runs.** They are kept. The equivalence tests use one value per mixture design.
- **Copies.** 114 mixture folders are exact copies of another run and are counted once.
- **Control run.** `mix_frequentist.csv` has 298 rows: the 297 mixture runs and a control run with a
  single profile (`n_comp` = 1), which the article does not count.

### Excluded searches

Three sustainable mixture searches are excluded from the analysis. A server failure interrupted them
on 7 October 2026. When they were resumed, they started with an upper bound that no repeated failure
on record supports, so their maximum throughput is not reliable. They could not be repeated.

| Deployment | Mixture | Experiment | Unsupported bound |
| --- | --- | --- | --- |
| Gemma | 3 % of 600–1000 / 1000–1500, 97 % of 100–300 / 300–600 | `Experiment_MIX_MST_2026-10-10_08-46-02` | 64 req/min |
| Llama | Equal parts of 1–100 / 1–100 and 600–1000 / 1000–1500 | `Experiment_MIX_MST_2026-10-09_08-18-02` | 64 req/min |
| Llama | Equal parts of 1–100 / 1–100 and 600–1000 / 1000–1500 | `Experiment_MIX_MST_2026-10-09_04-36-25` | 132 req/min |

Profiles are given as input / output tokens. The raw files are kept, and the searches are listed in
`EXCLUDED` (`analysis/brackets.py`). With them, the corrected capacity would cover 104 of 113
parameterisations (92 %) instead of 102 of 112 (91 %), and the correction factor of Gemma in the
sustainable regime would be 0.62 instead of 0.73.

### Known limitation of the Bayesian model

The model does not converge fully. Two instantaneous Llama runs failed far below their repetitions,
and the model can read them as a drop of the capacity or as random verdicts; each chain keeps one
reading. The exponent *q* and the order of the laws agree between chains. Without those two runs the
model with a free exponent converges (R-hat ≤ 1.02) and gives the same exponent. The diagnostics are in
`analysis/output/run.log` and `analysis/output/results.json` (`bayes.diagnostics`).

## Repeating the measurements

The load generator, which also runs the MoST searches, is
[MoST-experiment-environment](https://github.com/MoST-US/MoST-experiment-environment) (Apache 2.0).

1. Serve one of the models with vLLM 0.23.0 on one A40 GPU. The settings of the article are:

   | Setting | Value |
   | --- | --- |
   | `--max-num-seqs` | 128 |
   | `--gpu-memory-utilization` | 0.95 (servers started until 2026-09-10), 0.90 (from 2026-09-21) |
   | `--max-model-len` | Gemma 8,192; DeepSeek and Llama 131,072, 32,768 or 16,384, depending on the server |
   | Data type | bfloat16 (`auto`) |
   | Prefix caching | on (the vLLM default) |

2. Install the load generator and set its `.env` file, as its README explains. The values of the
   article are:

   | Setting | Value |
   | --- | --- |
   | `EXPERIMENT_TYPE` and `DURATION` | `MST` and `1800s`, or `MIT` and `120s` |
   | `REQ_MIN_START` | 256 |
   | `REQ_MIN_INCREASE_MULTIPLIER` | 2.0 |
   | `THRESHOLD_TYPE` and `STOP_THRESHOLD` | `relative` and 0.05 |
   | `ITERATION_HARD_LIMIT` | 15 |
   | `ITERATION_COOLDOWN_SECONDS` | 300 |
   | `REQUEST_TIMEOUT`, `TTFT_TIMEOUT` and `TPOT_TIMEOUT` | 300 |

3. Choose the workload: `TOKENS_LIST` for single profiles or `WORKLOAD_MIXES` for mixtures. The
   mixtures of the article are in the column `label` of `analysis/output/mix_frequentist.csv`.
4. Run `python experiment_automation.py`.

## Other material

These files come from the same measurements, but the article does not use them:

- The animations in `docs/` explain the composition of capacity in plain language, in English and
  Spanish.
- `analysis/latex/` holds tables, figures and a draft section on the composition of capacity and on
  sizing a token bucket from the burst factor.

These files, the web report and `analysis/README.md` use the names of earlier work, such as *Capacity
Units* and *additivity*.

## Licence

The data and the results are available under the
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/) licence
(`LICENSES/CC-BY-4.0.txt`), and the scripts under the
[Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) (`LICENSES/Apache-2.0.txt`).
`d3.min.js`, in `analysis/vendor/` and `docs/vendor/`, is part of D3 and keeps its own licence (ISC).
