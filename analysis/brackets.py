"""Final bracket [m, M] of a MoST search, rebuilt from its verdicts.

MoST (CLOSER 2026, Figs. 3 and 5) raises the lower bound m after every TRUE verdict, but lowers the upper bound M
only after two consecutive FALSE verdicts at the same rate: a FALSE is repeated once, and if the repetition is TRUE
the rate counts as sustainable. The exported SMALLEST_FALSE follows this rule in the instantaneous searches, but in
the sustainable searches of pure profiles it keeps the first FALSE verdict, even when the repetition was TRUE or was
never run. In 14 of those 120 searches it therefore ends at or below LARGEST_TRUE. LARGEST_TRUE is not affected.
"""
import numpy as np


def confirmed_upper_bound(rates, verdicts, exported=np.nan):
    """Last rate with two consecutive FALSE verdicts, in run order; `exported` if no failure was confirmed."""
    upper, pending = None, None
    for rate, ok in zip(rates, verdicts):
        if ok:
            pending = None
        elif pending == rate:
            upper, pending = rate, None
        else:
            pending = rate
    return exported if upper is None else upper
