from typing import Any

import numpy as np
import pandas as pd
import pytest

from medsignal.signals.stop_profiles import ingredient_class, profiles, top_quit_pts, wilson


def test_wilson_matches_known_interval() -> None:
    lo, hi = wilson(np.array([5]), np.array([10]))
    assert lo[0] == pytest.approx(0.2366, abs=1e-4)
    assert hi[0] == pytest.approx(0.7634, abs=1e-4)
    lo, hi = wilson(np.array([0]), np.array([20]))
    assert lo[0] == pytest.approx(0.0, abs=1e-12) and 0 < hi[0] < 0.2


def _labels() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "review_id": ["r1", "r2", "r3", "r4", "r5"],
            "discontinued": ["yes", "planned", "no", "yes", "not_stated"],
            "stop_reasons": [
                ["adverse_event"],
                ["adverse_event", "cost_access"],
                [],
                ["lack_of_efficacy"],
                [],
            ],
        }
    )


def test_profiles_rates_and_shares() -> None:
    group = pd.Series({"r1": "A", "r2": "A", "r3": "A", "r4": "B", "r5": "B"})
    out = profiles(_labels(), group, ["adverse_event", "lack_of_efficacy", "cost_access"])
    a = out.set_index("key").loc["A"]
    assert a["reviews"] == 3 and a["stopped"] == 2
    assert a["stopped_rate"] == pytest.approx(2 / 3)
    assert a["share_adverse_event"] == pytest.approx(1.0)
    assert a["share_cost_access"] == pytest.approx(0.5)  # multi-label: shares may sum past 1
    assert a["ae_stop_rate"] == pytest.approx(2 / 3)
    b = out.set_index("key").loc["B"]
    assert b["share_lack_of_efficacy"] == pytest.approx(1.0)
    assert b["ae_stop_rate"] == 0
    assert b["stopped_lo"] <= b["stopped_rate"] <= b["stopped_hi"]


def test_profiles_ignores_reviews_without_group() -> None:
    group = pd.Series({"r1": "A"})
    out = profiles(_labels(), group, ["adverse_event"])
    assert out["reviews"].tolist() == [1]


def test_top_quit_pts_only_counts_adverse_event_stops() -> None:
    mentions = pd.DataFrame(
        {
            "review_id": ["r1", "r1", "r2", "r4", "r3"],
            "pt": ["NAUSEA", "NAUSEA", "NAUSEA", "HEADACHE", "RASH"],
            "generic": [False, False, False, False, False],
        }
    )
    group = pd.Series({r: "A" for r in ["r1", "r2", "r3", "r4"]})
    top = top_quit_pts(_labels(), mentions, group, k=5)
    # r1 counted once despite two NAUSEA mentions; r4 stopped for lack of efficacy, r3 did not stop
    assert top == {"A": [("NAUSEA", 2)]}


class StubRx:
    def __init__(self, classes: dict[str, list[str]]) -> None:
        self.classes = classes

    def get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        names = self.classes.get(params["drugName"], [])
        items = [{"rxclassMinConceptItem": {"className": c}} for c in names]
        return {"rxclassDrugInfoList": {"rxclassDrugInfo": items}} if items else {}


def test_ingredient_class_for_combinations() -> None:
    rx = StubRx(
        {
            "ethinyl estradiol": ["Estrogen"],
            "norethindrone": ["Progestin"],
            "levonorgestrel": ["Progestin"],
        }
    )
    assert ingredient_class(rx, "ethinyl estradiol / norethindrone") == "Estrogen + Progestin"  # type: ignore[arg-type]
    assert ingredient_class(rx, "levonorgestrel") == "Progestin"  # type: ignore[arg-type]
    assert ingredient_class(rx, "gabapentin") is None  # type: ignore[arg-type]
    assert ingredient_class(rx, "gabapentin / levonorgestrel") is None  # type: ignore[arg-type]
