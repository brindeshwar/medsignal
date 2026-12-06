import pandas as pd

from medsignal.signals.build import faers_signals, on_label, review_signals, spelling_variants


def test_spelling_variants_and_label_match() -> None:
    assert {"diarrhoea", "diarrhea"} <= spelling_variants("DIARRHOEA")
    assert "edema peripheral" in spelling_variants("OEDEMA PERIPHERAL")
    assert "anemia" in spelling_variants("ANAEMIA")
    text = "Adverse reactions: Diarrhea, peripheral edema and headache were reported."
    assert on_label("DIARRHOEA", text)
    assert on_label("HEADACHE", text)
    assert not on_label("RASH", text)
    assert not on_label("EDEMA", "no oedematous changes")  # whole-word only
    assert on_label("ADDISON^S DISEASE", "cases of Addison's disease")


def test_review_and_faers_signals_shapes() -> None:
    mentions = pd.DataFrame(
        {
            "review_id": ["r1", "r2", "r3", "r4"],
            "pt": ["AMNESIA", "AMNESIA", "AMNESIA", "HEADACHE"],
            "generic": [False, False, False, False],
        }
    )
    ri = pd.DataFrame(
        {"review_id": ["r1", "r2", "r3", "r4", "r5"], "ingredient_key": ["z", "z", "z", "x", "x"]}
    )
    rev = review_signals(mentions, ri, ["z"])
    row = rev.set_index("pt").loc["AMNESIA"]
    assert (row["a"], row["b"], row["c"], row["d"]) == (3, 0, 0, 2)
    assert row["review_rate"] == 1.0

    drugs = pd.DataFrame({"ingredient": ["z"], "n_reports": [100]})
    dpt = pd.DataFrame({"ingredient": ["z"], "pt": ["AMNESIA"], "a": [10]})
    pts = pd.DataFrame({"pt": ["AMNESIA"], "n_reports": [50]})
    fa = faers_signals(drugs, dpt, pts, 10_000)
    r = fa.iloc[0]
    assert (r["a"], r["b"], r["c"], r["d"]) == (10, 90, 40, 9_860)
    assert bool(r["signal_evans"])
