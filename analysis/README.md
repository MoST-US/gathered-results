# SCALE capacity analysis: additivity and burst factor

Replication package for the evaluation of Capacity Units in the SCALE paper (*Making the most of
On-Premise LLMaaS with SCALE*, ICSOC 2026). It answers two questions with the MoST measurements of
this repository:

- **Additivity (RQ3).** Do the Capacity Units of different request classes add up when classes are
  mixed? SCALE's accounting, K_r = SK_max / MST_r with Σ K ≤ SK_max, predicts that a mix with class
  shares p_i has capacity C_mix = 1 / Σ (p_i / C_i), the weighted harmonic mean of the class
  capacities.
- **Burst factor (RQ4).** B_r = MIT_r / MST_r is how many times its sustainable (30-minute) rate a
  request class withstands during a 2-minute burst. SCALE prices requests with sustainable units and
  keeps instantaneous capacity as a safety threshold; both price classes the same way only if B_r is
  constant.
- **Token-bucket sizing (contribution).** SCALE refills Consumption Units with a token bucket but
  leaves its depth and the instantaneous safety threshold unspecified. The burst factor fixes both
  and bounds oversubscription under bursts:
  - **Rule 1, bucket depth:** b = (B − 1) · s · W, i.e. about 5 minutes of refill for B ≈ 3.5 and the
    2-minute MIT window W.
  - **Rule 2, throttling threshold in the user-facing currency:** Θ = B · SK_max per minute, averaged
    over W.
  - **Rule 3, burst-safe oversubscription:** ρ ≤ B / (1 + φ (B − 1)), where φ is the share of the
    allocation bursting at once. With ρ = 1.2, up to 77 % of the allocation may burst
    simultaneously.

Browse the results at the published site (`docs/`, see *Publishing* below) or open
`docs/index.html` locally.

## Main findings

| | Result |
| --- | --- |
| Combination law | Harmonic: q = −0.95 (95 % CrI −1.02 to −0.88); geometric and arithmetic laws clearly worse |
| Bias of mixes | −4.7 % on average (90 % CrI −8.9 % to +0.6 %), practically equivalent to 0 within ±10 % |
| Boundedness | 292 of 298 runs lie between the capacities of their slowest and fastest class |
| MIT vs MST | Same law and mean bias; individual predictions twice as precise in MIT (90 % band ±13 % vs ±38 %) |
| Heaviest class | 600–1000 in / 1000–1500 out breaks additivity, in a model-dependent way |
| Stability | Repeated runs differ by < 2 %; departures are design-specific, not noise |
| Burst factor | ≈ 3.5 for every model (pairwise ratios within 3.7 % of 1); 78 % of classes within ±15 %; short answers +11 % |
| Token bucket | Depth ≈ 5 min of refill (4.6 min with the conservative B = 3.30); Θ ≈ 7,400–8,400 units/min; with ρ = 1.2, φ ≤ 77 % |
| Paper's Table 3 | Its burst values equal 21× the sustained rate; the measured B gives a Basic plan 13 requests per 2 min and a 10-request bucket |

The figures quoted in the paper come from `latex/macros.tex`, which is regenerated with the
results, so text and data cannot drift apart.

## Layout

```
analysis/
├── run_all.py                  # one command: analysis -> LaTeX assets -> site
├── additivity_analysis.py      # data loading, frequentist and Bayesian additivity analysis
├── burst_analysis.py           # burst factor B = MIT/MST (frequentist and Bayesian)
├── taas_rq_analysis.py         # TAAS article: RQ1 repeatability, RQ2 transfer, RQ3 request-count baseline
├── taas_token_costs.py         # TAAS article: output-token and affine baselines of RQ3
├── brackets.py                 # bounds of a search rebuilt with the rules of MoST, and searches left out
├── latex_export.py             # macros, tables, figures, draft section for the paper
├── build_report.py             # statistical report (HTML, interactive)
├── build_animations.py         # didactic animations (HTML, English and Spanish)
├── translate_animations.py     # derives the English animations template from the Spanish one
├── build_site.py               # assembles docs/ (GitHub Pages root, offline-capable)
├── report_template.html, animations_template.html, animations_template_en.html
├── vendor/d3.min.js            # d3 v7.9.0 (ISC licence), so that the pages work offline
├── requirements.txt            # pinned versions
├── output/                     # results.json, mix_frequentist.csv, run.log
├── latex/                      # macros.tex, tables/, figures/, section_additivity_burst.tex, preview.pdf
└── INTERPRETACION.md           # plain-language interpretation (Spanish, for the research group)
docs/                           # published site: index, report, animations, LaTeX assets, data
```

## Reproducing

Requirements: Python ≥ 3.12 (results were produced with 3.14) and, optionally, `pdflatex` for the
LaTeX preview.

```bash
python -m venv .venv && . .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r analysis/requirements.txt
python analysis/run_all.py                # full pipeline, ~15-30 min on 4 cores
python analysis/run_all.py --skip-bayes   # frequentist part only, a few minutes
python analysis/run_all.py --reuse        # rebuild LaTeX assets and site from analysis/output
python analysis/taas_rq_analysis.py       # TAAS RQ1/RQ2 tables and request-count baseline -> analysis/output/taas/ (needs mix_frequentist.csv)
python analysis/taas_token_costs.py       # TAAS token-cost baselines -> analysis/output/taas/ (needs output/units.pkl)
```

On Windows, create the virtual environment in a short path (for example `C:\venvs\scale`): pip fails
on long paths unless Windows long-path support is enabled.

The Bayesian part uses NUTS with 4 chains × 600 draws and fixed seeds. Re-runs on other platforms
give the same conclusions; the last digit of some posterior summaries may change. Convergence
diagnostics are written to `output/run.log` and `output/results.json` (`bayes.diagnostics`).

**Known limitation.** The models of the mixes have more than one mode. Two instantaneous Llama runs failed at
rates well below those of their repetitions, and the model can read them as a real drop of the capacity or as random verdicts.
NUTS chains stay in one of the two readings, so the split-R-hat of the effects of those runs is far above 1.05 on some
platforms, also with the data before the correction of December 2026. The exponent q, the bias and the comparison
of laws agree between chains. Without those two runs the model with a free exponent converges (R-hat ≤ 1.02) and gives
q = −0.95 (95 % CrI −1.02 to −0.88).

### Data processing notes

- Each MoST search run (cell or mix, one experiment folder) is a unit; its capacity is latent and
  observed only through pass/fail verdicts at the probed rates.
- **Final bracket**: the lower bound of a search is the highest rate that passed and the upper bound the last rate
  that failed twice in a row, as in the MoST algorithm. Both are rebuilt from all the verdicts (`brackets.py`),
  because the exported `LARGEST_TRUE` and `SMALLEST_FALSE` leave out the last run of most searches, and
  `SMALLEST_FALSE` keeps unconfirmed failures in the sustainable searches of pure classes.
- **Rate of the last run**: a search stopped by the limit of 15 runs stores its last run with the rate `LARGEST_TRUE`
  instead of the rate that was sent. `brackets.py` restores it in the 84 searches concerned; the Bayesian models use
  the restored rate too. The raw files are not modified.
- **Searches left out**: three sustainable mix searches (one of Gemma, two of Llama) that a server failure interrupted
  on 2026-10-07 and that were resumed with an upper bound no recorded run supports. They are listed in `EXCLUDED`
  (`brackets.py`); the raw files are kept.
- **Repeated runs** of a design are kept and modelled as runs nested in designs (design effect plus
  run effect); frequentist tests take the design as the unit.
- **Exact copies**: 114 mix folders are byte-identical copies of another run (same iteration
  timestamps and `results.csv`, stored under a second folder name or copied into a later
  experiment). They are counted once.
- The Bayesian additivity model is fitted in two stages: pure-class capacities from pure runs only,
  then the mixes with those capacities fixed and their uncertainty propagated (a "cut" that keeps a
  few extreme mixes from distorting the pure-class estimates).

## Using the LaTeX assets in the paper

Copy `analysis/latex/` (or unzip `docs/latex-assets.zip`) next to the paper and add to the
preamble:

```latex
\usepackage{booktabs,multirow,graphicx,xspace,amsmath}
\input{latex/macros}       % \scaleQHatBayes, \scaleBurstMedian, ... (115 constants)
```

Then `\input{latex/section_additivity_burst}` for the draft subsections, or use the tables
(`\input{latex/tables/tab_laws}` inside a `table` environment) and figures
(`\includegraphics{latex/figures/fig_burst}`) individually. Paths inside the draft section are
relative to `latex/`; adjust them, or set `\graphicspath`, when the files live elsewhere.
`preview.tex` compiles everything with the LNCS class. The draft also contains a subsection,
*Sizing the token bucket from the burst factor*, written as a contribution (Rules 1–3, Tables
`tab_token_bucket` and `tab_plans`, Figure `fig_token_bucket`), and, in its header, suggested
bullets for the list of contributions in the introduction. The draft cites `TODO-denning-buzen` as a
placeholder for the operational-analysis reference.

## Publishing

**GitHub Pages.** The site is the `docs/` folder, built locally with `python analysis/run_all.py`
and committed. `.github/workflows/artifact.yml` publishes it on every push to `main` that changes
`docs/` (or by hand: *Actions → artifact → Run workflow*). Its checkout is sparse, so only `docs/`
is downloaded and the ~20 GB of measurement data never are. Enable it once in *Settings → Pages →
Build and deployment → Source: GitHub Actions*. Do not use *Deploy from a branch*: that mode clones
the whole repository.

**Zenodo.** Every page works from `file://`, so an archive of the repository is a complete
artifact. Note that the repository tracks about 20 GB of request-level files
(`MIT_MST_results/**/results_from_json.csv`); the analysis only needs the 1 KB `results.csv`
summaries. Two options:

1. *GitHub integration*: enable the repository in Zenodo and publish a GitHub release; Zenodo
   archives the release and reads `.zenodo.json`. With ~20 GB of tracked data the release archive is
   large and may be slow or fail to transfer.
2. *Manual upload (recommended)*: upload two files to one Zenodo record, a small archive with the
   code, `docs/`, `analysis/` and the `results.csv` summaries (enough to reproduce everything), and
   a separate archive with the request-level `results_from_json.csv` files. For example:

   ```bash
   git ls-files | grep -v results_from_json.csv | zip -@ scale-artifact.zip
   git ls-files | grep results_from_json.csv | zip -@ scale-request-level-data.zip
   ```

Citation metadata is in `CITATION.cff`. Keep the deposit anonymous while the paper is under
double-blind review (Zenodo allows restricted or anonymous records; complete the authors and the
licence for the camera-ready version).
