# Replicating the SCALE experiment

This guide explains how to repeat the measurements and the analysis of the article *SCALE: System
Capacity Abstraction for LLMaaS Engineering* on any LLM deployment.

It does not explain how to deploy the LLM. SCALE treats the deployment as a black box: the model, the
hardware, the serving software and its settings are your choice. Section 2 lists the few things the
deployment must provide for the experiment to run and for its results to be valid.

| Repository | Role |
| --- | --- |
| [MoST-experiment-environment](https://github.com/MoST-US/MoST-experiment-environment) | Sends the requests and searches for the maximum throughput |
| [gathered-results](https://github.com/MoST-US/gathered-results) | Published measurements and analysis scripts |

The other MoST repositories (dashboard, API, watchdog, Gatling simulations) are not needed.

To check the published results without measuring anything, go straight to Section 8.

## 1. What the experiment does

A **MoST search** finds the highest request rate that a deployment can serve with an acceptable quality
of service. It sends requests at a fixed rate for a time window, decides whether the deployment passed,
and changes the rate:

1. **Bracketing.** Start at 256 requests/min and double the rate until it fails. If the first rate fails,
   halve it until one passes.
2. **Binary search.** Test the midpoint between the highest rate that passed and the lowest that failed,
   until the two differ by 5 % or less, or until 15 iterations.

A failure counts only if it happens twice in a row at the same rate.

Each search uses one of two **regimes**:

| Regime | Name in the tool | Window | An iteration passes if |
| --- | --- | --- | --- |
| Sustainable (*S*) | `MST` | 30 min | At least 95 % of the requests succeed, response times do not get worse between the two halves of the window, and the median of completed requests per minute is at least 95 % of the rate sent |
| Instantaneous (*I*) | `MIT` | 2 min | At least 95 % of the requests succeed and, during bracketing, the completed throughput keeps growing |

*Do not get worse* means that a Welch t-test finds no difference between the halves (p ≥ 0.1), or that
the first half was the slower one. The first and last 5 minutes of the window are left out of this test.

Each search measures one **workload**:

- a **profile**: an interval of input tokens and an interval of output tokens, such as
  `1-100:300-600`; or
- a **mixture**: several profiles, each with its proportion of the requests.

## 2. What the deployment must provide

### Interface

These points are mandatory. The load generator does not work without them.

| Requirement | Detail |
| --- | --- |
| Plain HTTP, no authentication | The tool calls `http://<host>:<port>` and sends no API key. If your service needs HTTPS or a key, put a local proxy in front that adds them |
| `GET /v1/models` | Must return the model in OpenAI format. The tool uses the first model of the list |
| `POST /v1/completions` with streaming | OpenAI text completions format, sent as server-sent events. The chat endpoint is not used |
| Usage in every chunk | Each streamed chunk must include `usage.completion_tokens`, the running count. The tool asks for it with `stream_options: {"include_usage": true, "continuous_usage_stats": true}` |
| `finish_reason` and `stop_reason` in every choice | Both keys must be present, with the value `null` until the end. Without `stop_reason`, every request counts as failed |
| Exact output length | The server must accept and obey `min_tokens`, `max_tokens` and `ignore_eos`. The experiment fixes the output length of each request with them |
| Context length | At least 2,500 tokens (1,000 of input and 1,500 of output), plus a margin: prompt lengths are counted with the GPT-2 tokenizer, so your model may count more |

vLLM meets all of these. Other servers may need a small adapter, usually for `usage` and `stop_reason`.

Quick check, with your own address and model name:

```bash
curl http://HOST:PORT/v1/models

curl -N http://HOST:PORT/v1/completions -H "Content-Type: application/json" -d '{
  "model": "MODEL", "prompt": "Hello", "min_tokens": 5, "max_tokens": 5, "ignore_eos": true,
  "temperature": 0, "seed": 42, "stop": [], "stream": true,
  "stream_options": {"include_usage": true, "continuous_usage_stats": true}}'
```

The second command must show chunks with `usage` and `stop_reason`, and the count must end at 5.

### Conditions for valid results

- **Same configuration throughout.** Costs and capacity describe one configuration. If you change the
  model, the hardware, the number of replicas or a server setting, it is another deployment and you
  start again. Turn automatic scaling off.
- **No other traffic** during the measurements.
- **No rate limit or short timeout in between.** A gateway that rejects requests, or that cuts
  connections before 5 minutes, would be measured instead of the LLM.
- **Write the configuration down**: model, hardware, serving software and version, and every setting
  that is not the default. Include the limit of concurrent requests, the maximum context length, the
  data type and whether prefix caching is on. Prompts repeat during a run, so prefix caching can change
  the result.

## 3. Prepare the client

The client is the machine that sends the requests. It needs:

- Linux with Bash, Git and Python 3.11 or later. It does not need a GPU.
- A fast, stable connection to the deployment.
- **A high limit of open files.** Every request in progress uses a thread and a connection, and in the
  published campaign some overloaded runs had about 25,000 at once.
- **Disk space and memory.** The tool stores about 390 bytes per generated token. A 30-minute run at
  256 requests/min with 1,250 output tokens per request writes about 3.7 GB, and the file is then read
  into memory.

```bash
git clone https://github.com/MoST-US/MoST-experiment-environment.git
cd MoST-experiment-environment
git checkout 98ff161                 # version of 2026-10-07, used to write this guide

python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt "setuptools<81" "pytest<9.1"
ulimit -n 65536
```

The two version limits are necessary: with newer versions of `setuptools` and `pytest`, the tool stops
with `No module named 'pkg_resources'` or `No module named '_pytest.python_api'`.

Keep the environment active whenever you run the tool, and set `ulimit` again in each new terminal.

## 4. Configure

```bash
cp .env.example .env
mkdir -p workloads
```

Edit these lines of `.env`. Leave the others as they are.

| Variable | Sustainable | Instantaneous |
| --- | --- | --- |
| `URL` | `HOST:PORT`, without `http://` | Same |
| `REQUESTS_DIR` | `workloads` | Same |
| `EXPERIMENT_TYPE` | `MST` | `MIT` |
| `DURATION` | `1800s` | `120s` |

Check that these keep the values of the article, which are the ones in `.env.example`:

| Variable | Value |
| --- | --- |
| `REQ_MIN_START` | `256` |
| `REQ_MIN_INCREASE_MULTIPLIER` | `2.0` |
| `THRESHOLD_TYPE`, `STOP_THRESHOLD` | `relative`, `0.05` |
| `ITERATION_HARD_LIMIT` | `15` |
| `ITERATION_COOLDOWN_SECONDS` | `300` |
| `FILTER_BUFFER` | `300` |
| `REQUEST_TIMEOUT`, `TTFT_TIMEOUT`, `TPOT_TIMEOUT` | `300` |
| `FRAC_GREEDY` | `1.0` |

The success threshold is 95 % by default. To change it, set `SUCCESS_RATE_THRESHOLD`; the variable
`SUCCESS_RATE` of `.env.example` has no effect.

### Test the setup first

Run one short instantaneous search before you start a campaign that lasts days:

```
EXPERIMENT_TYPE=MIT
DURATION=20s
ITERATION_COOLDOWN_SECONDS=5
TOKENS_LIST=600-1000:1-100
```

```bash
python -u experiment_automation.py 2>&1 | tee test.log
```

It is ready if the first iterations say `Evaluation result: Success` and the run ends with
`Archived 1 result folder(s)`. If every iteration fails with a success rate of 0 %, the deployment does
not meet the interface of Section 2. Then restore the values above.

Do not test the sustainable regime with a window of a minute or less: its rule on completed requests per
minute needs several full minutes.

## 5. Measure the profiles

The article uses 20 profiles: 4 input intervals by 5 output intervals. They are already in the
`TOKENS_LIST` of `.env.example`:

```
TOKENS_LIST=1-100:1-100,1-100:100-300,1-100:300-600,1-100:600-1000,1-100:1000-1500,100-300:1-100,100-300:100-300,100-300:300-600,100-300:600-1000,100-300:1000-1500,300-600:1-100,300-600:100-300,300-600:300-600,300-600:600-1000,300-600:1000-1500,600-1000:1-100,600-1000:100-300,600-1000:300-600,600-1000:600-1000,600-1000:1000-1500
```

Run the tool once per regime and repetition:

```bash
nohup python -u experiment_automation.py > profiles_S_1.log 2>&1 &
```

| Regime | Repetitions in the article | Minimum time of one repetition |
| --- | --- | --- |
| Sustainable | 2 | 138 h (5.8 days) |
| Instantaneous | 4 | 28 h |

The times assume 12 iterations per search, the average of the article, and count only windows and pauses.
Expect more, because each iteration also waits for the last requests and processes the results.

- **First run.** The tool prepares the prompts by sending each of them once to the deployment, one at a
  time (about 4,700 requests in total). It keeps them in `workloads/` and uses them again later.
- **Order.** Measure the profiles before the mixtures. The mixtures need their results, and preparing
  the prompts takes longer if you start with mixtures.
- **With Slurm.** Use `bash submit_experiment.sh`. First adapt `experiment_automation.slurm` to your
  cluster: it expects a Conda environment called `fmperf-env`.
- **One campaign per copy.** Two campaigns running from the same folder overwrite each other's files. Do
  not run two against the same deployment either.

## 6. Measure the mixtures

The article mixes five profiles: the four corners of the grid and a central one. When `WORKLOAD_MIXES`
is set, the tool ignores `TOKENS_LIST`.

**a) Equal-count mixtures (both regimes).** Six pairs, with half of the requests each:

```
WORKLOAD_MIXES=[(1-100:1-100,0.5),(600-1000:1000-1500,0.5)],[(1-100:1000-1500,0.5),(600-1000:1-100,0.5)],[(100-300:300-600,0.5),(1-100:1-100,0.5)],[(100-300:300-600,0.5),(1-100:1000-1500,0.5)],[(100-300:300-600,0.5),(600-1000:1-100,0.5)],[(100-300:300-600,0.5),(600-1000:1000-1500,0.5)]
```

**b) Load-balanced mixtures (both regimes).** The same pairs, but each profile uses the same share of the
capacity. The proportions depend on your deployment and on the regime, so calculate them from your own
results of Section 5:

```bash
python mix_alpha_from_results.py --results Experiment_MST_YYYY-MM-DD_HH-MM-SS --profiles '(1-100:1-100,600-1000:1000-1500),(1-100:1000-1500,600-1000:1-100),(100-300:300-600,1-100:1-100),(100-300:300-600,1-100:1000-1500),(100-300:300-600,600-1000:1-100),(100-300:300-600,600-1000:1000-1500)'
```

Copy the `WORKLOAD_MIXES=` line that it prints into `.env`. For the instantaneous regime, use an
`Experiment_MIT_...` folder. The command also suggests a starting rate; keep 256, as in the article.

**c) Mixtures of four and five profiles (instantaneous regime only).** They are also load-balanced:

```bash
python mix_alpha_from_results.py --results Experiment_MIT_YYYY-MM-DD_HH-MM-SS --profiles '(1-100:1-100,1-100:1000-1500,600-1000:1-100,600-1000:1000-1500),(1-100:1-100,1-100:1000-1500,600-1000:1-100,600-1000:1000-1500,100-300:300-600)'
```

Run each set with `python -u experiment_automation.py`, as before. Measuring every mixture once takes at
least 83 h in the sustainable regime (12 mixtures) and 20 h in the instantaneous one (14 mixtures). The
article repeated most of them; repeat as many as you can, to see how much the results vary.

## 7. Check the measurements

When it finishes, the tool stores everything in `results/`:

```
results/Experiment_<MST|MIT>_<date>/<profile>/<iteration>/results.csv        profiles
results/Experiment_MIX_<MST|MIT>_<date>/mix_.../<iteration>/results.csv      mixtures
```

Each `results.csv` describes one iteration. These are the main columns:

| Column | Meaning |
| --- | --- |
| `REQ_MIN` | Rate sent, in requests per minute |
| `EVALUATION` | `TRUE` if the iteration passed |
| `FINISHED` | `TRUE` in the last iteration of the search |
| `TERMINATION_REASON` | Filled in if the search reached 15 iterations |
| `ADDITIVE_TRUE_PROPORTIONS` | Proportions of the mixture that were really sent |

`output.csv`, in the same folder, has one row per request.

Before the analysis, check that:

- **Every search has a row with `FINISHED=TRUE`.** One stopped by the limit of 15 iterations during the
  binary search is still valid: its interval is only wider. One stopped during bracketing is not.
- **`RESPONSES_OUTSIDE_EXPECTED_INTERVAL` is close to 0 in the iterations that passed.** If not, the
  deployment does not obey the output length.
- **No search was interrupted.** If the deployment or the client failed, repeat the whole search. The
  article excludes three searches for this reason.

Do not take the maximum throughput from `LARGEST_TRUE` and `SMALLEST_FALSE`: in most searches they leave
out the last iteration. The analysis scripts rebuild both limits from all the iterations. Do not use the
column `SUCCESS_RATE` either; take `success_rate` from `output.csv`.

## 8. Analyse

```bash
git clone https://github.com/MoST-US/gathered-results.git
cd gathered-results
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r analysis/requirements.txt     # needs Python 3.12 or later
```

The repository is large. The analysis needs only the `results.csv` files.

### Published results

```bash
python analysis/additivity_analysis.py --out analysis/output    # RQ3; 15-30 min
python analysis/taas_rq_analysis.py                             # RQ1, RQ2 and arithmetic mean of RQ3
python analysis/taas_token_costs.py                             # token costs of RQ3
python analysis/taas_units_analysis.py                          # Appendix A
```

Keep this order. Add `--skip-bayes` to the first command for a check of a few minutes without the
Bayesian model. The `README.md` of that repository says which file holds each table of the article.

### Your own deployment

1. Copy your `Experiment_...` folders to `MIT_MST_results/<model>-<hardware>-<n>gpus/`.
2. Add that folder name, with a short label, to the dictionary at the top of three scripts:
   `MODEL_NAMES` in `additivity_analysis.py`, and `MODELS` in `taas_rq_analysis.py` and
   `taas_units_analysis.py`. For example:

   ```python
   "my-model-H100-1gpus": "My model",
   ```

3. Run the four commands above. Do not use `run_all.py`: it also builds figures and pages written for the
   three deployments of the article.

**Keep at least two deployments in `MIT_MST_results/`**, for example yours and the published ones. With
only one, the first script stops with an error, and RQ2 has nothing to compare. Always check that it ended
without errors, because the next script would otherwise read the old results without a warning.

If you remove the published deployments, also set `EXCLUDED = set()` in `analysis/brackets.py`.

**Correction factor and coverage (RQ3).** No script calculates them. Use
`analysis/output/mix_frequentist.csv`, without the rows with `n_comp` = 1:

1. For each parameterisation (`label`) of a deployment and regime, take the median of `c_obs / H`.
2. The correction factor κ of that deployment and regime is the smallest of these medians.
3. For the coverage, calculate κ again without each set of profiles (`comps`) in turn. A left-out
   parameterisation is covered if its median is at least that κ.

## 9. What to compare

Your maximum throughputs will differ from the published ones, because they belong to your deployment.
What SCALE claims, and what you can check, is this:

| Question | In the article | It holds in your deployment if |
| --- | --- | --- |
| RQ1, repeatability | Median difference between repetitions of 0 % | The median difference is not larger than the median width of the final interval |
| RQ2, transferability | The order of the costs is almost the same (Kendall's W of 0.999 *I* and 0.993 *S*); their size is not | No threshold: compare the order and the size of the costs with those of another deployment |
| RQ3, prediction | Median error of 6.9 %, against 9.9 % (affine token costs), 13.2 % (output tokens) and 46.2 % (arithmetic mean) | The measured costs give a smaller median error than the three alternatives |
| RQ3, corrected capacity | Not overestimated in 102 of 112 cases (91 %) | It is not overestimated in at least 90 % of the left-out cases |

To repeat the article's own numbers, you need its three deployments. Their settings are in the
`README.md` of `gathered-results`.

## 10. Common problems

| Symptom | Cause |
| --- | --- |
| `No module named 'pkg_resources'` or `'_pytest.python_api'` | The version limits of Section 3 are missing |
| `Unable to discover model from URL` | Wrong `URL`, or no `/v1/models`. Write the address without `http://` |
| `Workload generation failed` | The deployment did not return the expected chunks or the exact output length. The cause is a few lines above in the log |
| Success rate of 0 % at every rate | `usage` or `stop_reason` is missing from the chunks |
| `Too many open files` or `can't start new thread` | Raise the limits of the client (`ulimit -n`, `ulimit -u`) |
| The rate falls to 1 and never passes | The deployment cannot serve that workload within 5 minutes per request, or it does not accept that context length |
| `ZeroDivisionError` in `additivity_analysis.py` | There is only one deployment in `MIT_MST_results/` |
