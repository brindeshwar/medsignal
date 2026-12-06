"""Disproportionality statistics (PRR, ROR with 95% CI) from 2x2 counts.

For drug D and event E over a set of reports (FAERS reports, or reviews):

                 E     not E
    D            a       b
    other drugs  c       d

PRR = [a / (a + b)] / [c / (c + d)];  ROR = (a d) / (b c).
CIs use the usual log-normal approximations (Rothman; van Puijenbroek et al. 2002).
Signal rule (Evans et al. 2001): a >= 3, PRR >= 2 and chi-squared (Yates) >= 4; we also report
ROR lower bound > 1. Signals are hypotheses for review, not evidence of causation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

Z95 = 1.959964


def disproportionality(
    a: np.ndarray | pd.Series,
    b: np.ndarray | pd.Series,
    c: np.ndarray | pd.Series,
    d: np.ndarray | pd.Series,
    continuity: float = 0.5,
) -> pd.DataFrame:
    """PRR, ROR, their 95% CIs, Yates chi-squared and the Evans signal flag, row-wise.

    ``continuity`` is added to all four cells of rows with a zero cell, so estimates stay finite
    (Haldane-Anscombe correction); rows without zeros are untouched.
    """
    a, b, c, d = (np.asarray(x, dtype=float) for x in (a, b, c, d))
    zero = (a == 0) | (b == 0) | (c == 0) | (d == 0)
    ka, kb, kc, kd = (np.where(zero, x + continuity, x) for x in (a, b, c, d))

    prr = (ka / (ka + kb)) / (kc / (kc + kd))
    se_prr = np.sqrt(1 / ka - 1 / (ka + kb) + 1 / kc - 1 / (kc + kd))
    ror = (ka * kd) / (kb * kc)
    se_ror = np.sqrt(1 / ka + 1 / kb + 1 / kc + 1 / kd)

    n = a + b + c + d
    num = np.maximum(np.abs(a * d - b * c) - n / 2, 0) ** 2 * n
    den = (a + b) * (c + d) * (a + c) * (b + d)
    chi2 = np.divide(num, den, out=np.zeros_like(num), where=den > 0)

    out = pd.DataFrame(
        {
            "a": a.astype(int),
            "prr": prr,
            "prr_lo": np.exp(np.log(prr) - Z95 * se_prr),
            "prr_hi": np.exp(np.log(prr) + Z95 * se_prr),
            "ror": ror,
            "ror_lo": np.exp(np.log(ror) - Z95 * se_ror),
            "ror_hi": np.exp(np.log(ror) + Z95 * se_ror),
            "chi2_yates": chi2,
        }
    )
    out["signal_evans"] = (out["a"] >= 3) & (out["prr"] >= 2) & (out["chi2_yates"] >= 4)
    out["signal_ror"] = (out["a"] >= 3) & (out["ror_lo"] > 1)
    return out


def contingency(units: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """2x2 cells for every observed (drug, event).

    ``units``: one row per report/review with its single ``drug`` (column ``unit``, ``drug``),
    including units without any event. ``events``: (``unit``, ``event``) occurrences; a unit counts
    once per event however often the event is mentioned.
    """
    u = units[["unit", "drug"]].drop_duplicates("unit")
    e = events[["unit", "event"]].drop_duplicates().merge(u, on="unit")
    n_units = len(u)
    per_drug = u.groupby("drug").size()
    per_event = e.groupby("event").size()
    t = e.groupby(["drug", "event"]).size().rename("a").reset_index()
    t["n_drug"] = t["drug"].map(per_drug)
    t["n_event"] = t["event"].map(per_event)
    t["b"] = t["n_drug"] - t["a"]
    t["c"] = t["n_event"] - t["a"]
    t["d"] = n_units - t["n_drug"] - t["c"]
    return t
