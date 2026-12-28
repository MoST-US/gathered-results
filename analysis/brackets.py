"""Final bracket [m, M] of a MoST search, rebuilt from its verdicts.

MoST (CLOSER 2026, Figs. 3 and 5) raises the lower bound m after every TRUE verdict, but lowers the upper bound M
only after two consecutive FALSE verdicts at the same rate: a FALSE is repeated once, and if the repetition is TRUE
the rate counts as sustainable. The bounds exported by the tool differ from this rule in three ways:

  * SMALLEST_FALSE keeps the first FALSE verdict in the sustainable searches of pure profiles, even when the
    repetition was TRUE or was never run.
  * LARGEST_TRUE and SMALLEST_FALSE of the last row leave out the verdict of that row in most searches, because the
    tool stops before it updates the bounds.
  * A search stopped by the limit of 15 runs stores its last run with the rate LARGEST_TRUE, not with the rate that
    was sent. The number of requests of those runs matches the rate given by `tested_rates` (ratio 1.003 on average,
    as in the other runs), not the stored one (1.051).

`tested_rates` restores the rate of that last run and `search_bracket` rebuilds both bounds with every verdict.
"""
import numpy as np

RUN_LIMIT = "STOPPED_STAGE2_ITERATION_LIMIT_EXCEEDED"

# Searches left out of the analysis: a server failure interrupted them on 2026-10-07, and they were resumed with an
# upper bound (64 req/min; 132 req/min in the third one) that no recorded pair of failures supports. They could not be
# repeated.
EXCLUDED = {
    ("google_gemma-7b-A40-1gpus", "Experiment_MIX_MST_2026-10-10_08-46-02",
     "mix_600-1000_1000-1500@0.030303+100-300-e7edaa24"),
    ("meta-llama_Llama-3.1-8B-Instruct-A40-1gpus", "Experiment_MIX_MST_2026-10-09_08-18-02",
     "mix_1-100_1-100@0.5+600-1000-9c0a5353"),
    ("meta-llama_Llama-3.1-8B-Instruct-A40-1gpus", "Experiment_MIX_MST_2026-10-09_04-36-25",
     "mix_1-100_1-100@0.5+600-1000-9c0a5353"),
}


def confirmed_bounds(rates, verdicts):
    """(m, M, pending) after the given runs: highest TRUE rate, last rate with two consecutive FALSE verdicts and
    rate of a FALSE that is still to be repeated; None where there is none."""
    lower, upper, pending = None, None, None
    for rate, ok in zip(rates, verdicts):
        if ok:
            lower, pending = rate if lower is None else max(lower, rate), None
        elif pending == rate:
            upper, pending = rate, None
        else:
            pending = rate
    return lower, upper, pending


def tested_rates(rates, verdicts, termination_reason):
    """Rates really sent, in run order. Only the last run of a search stopped by the run limit changes: it was either
    the repetition of an unconfirmed FALSE or the next midpoint of the binary search."""
    rates = [float(r) for r in rates]
    if RUN_LIMIT in str(termination_reason):
        lower, upper, pending = confirmed_bounds(rates[:-1], list(verdicts)[:-1])
        rates[-1] = pending if pending is not None else (lower + upper) / 2
    return rates


def restore_tested_rates(d, by):
    """Replace REQ_MIN with the tested rates; `d` holds one row per run, sorted in run order within each search.
    EVALUATION must be boolean. The stored value is kept in REQ_MIN_STORED."""
    d = d.reset_index(drop=True)
    d["REQ_MIN_STORED"] = d.REQ_MIN
    rates = d.REQ_MIN.astype(float).to_numpy(copy=True)
    for idx in d.groupby(by, sort=False).indices.values():
        x = d.iloc[idx]
        rates[idx] = tested_rates(x.REQ_MIN, x.EVALUATION, x.TERMINATION_REASON.iloc[-1])
    d["REQ_MIN"] = rates
    return d


def search_bracket(rates, verdicts, exported_upper=np.nan):
    """(m, M) of a finished search from all its verdicts; M is `exported_upper` if no failure was confirmed."""
    lower, upper, _ = confirmed_bounds(rates, verdicts)
    return (np.nan if lower is None else lower), (exported_upper if upper is None else upper)
