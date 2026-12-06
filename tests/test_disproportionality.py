import numpy as np
import pandas as pd
import pytest

from medsignal.signals.disproportionality import contingency, disproportionality


def test_known_2x2_values() -> None:
    # a=10, b=90, c=20, d=880 -> PRR = 0.1 / (20/900) = 4.5 ; ROR = 10*880 / (90*20) = 4.888...
    r = disproportionality([10], [90], [20], [880]).iloc[0]
    assert r["prr"] == pytest.approx(4.5)
    assert r["ror"] == pytest.approx(8800 / 1800)
    se = np.sqrt(1 / 10 + 1 / 90 + 1 / 20 + 1 / 880)
    assert r["ror_lo"] == pytest.approx(np.exp(np.log(8800 / 1800) - 1.959964 * se))
    assert r["prr_lo"] < r["prr"] < r["prr_hi"]
    # Yates chi-squared by hand: n=1000, |ad-bc|=7000, (7000-500)^2*1000 / (100*900*30*970)
    assert r["chi2_yates"] == pytest.approx(6500**2 * 1000 / (100 * 900 * 30 * 970))
    assert bool(r["signal_evans"]) and bool(r["signal_ror"])


def test_zero_cell_gets_continuity_and_no_signal_below_three() -> None:
    r = disproportionality([2], [0], [5], [100]).iloc[0]
    assert np.isfinite(r["ror"]) and np.isfinite(r["prr"])
    assert not r["signal_evans"] and not r["signal_ror"]  # a < 3


def test_contingency_counts_units_once() -> None:
    units = pd.DataFrame({"unit": ["r1", "r2", "r3", "r4"], "drug": ["A", "A", "B", "B"]})
    events = pd.DataFrame(
        {"unit": ["r1", "r1", "r2", "r3"], "event": ["NAUSEA", "NAUSEA", "HEADACHE", "NAUSEA"]}
    )  # r1 mentions nausea twice; r4 (drug B) has no event
    t = contingency(units, events).set_index(["drug", "event"])
    row = t.loc[("A", "NAUSEA")]
    assert (row["a"], row["b"], row["c"], row["d"]) == (1, 1, 1, 1)
    assert t.loc[("A", "HEADACHE"), "d"] == 2  # B units r3, r4 without headache
