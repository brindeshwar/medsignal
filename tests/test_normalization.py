import numpy as np
import pytest

from medsignal.evaluation.normalization import bcubed, bcubed_ci
from medsignal.normalization.link import Linker, norm_mention


def test_bcubed_perfect_and_degenerate() -> None:
    gold = ["a", "a", "b"]
    assert bcubed(gold, ["x", "x", "y"])["f1"] == pytest.approx(1.0)
    one = bcubed(gold, ["x", "x", "x"])  # everything merged: full recall, low precision
    assert one["recall"] == pytest.approx(1.0)
    assert one["precision"] == pytest.approx((2 / 3 + 2 / 3 + 1 / 3) / 3)
    single = bcubed(gold, ["1", "2", "3"])  # everything split: full precision, low recall
    assert single["precision"] == pytest.approx(1.0)
    assert single["recall"] == pytest.approx((1 / 2 + 1 / 2 + 1) / 3)


def test_bcubed_rejects_length_mismatch() -> None:
    with pytest.raises(ValueError):
        bcubed(["a"], [])


def test_bcubed_ci_brackets_point_estimate() -> None:
    gold = ["a", "a", "b", "b", "c", "c"]
    pred = ["x", "x", "y", "z", "w", "w"]
    ci = bcubed_ci(gold, pred, ["d1", "d1", "d2", "d2", "d3", "d3"], n_boot=200, seed=1)
    assert ci["f1_lo"] <= bcubed(gold, pred)["f1"] <= ci["f1_hi"]


def test_linker_prefers_exact_name_then_cosine() -> None:
    terms = ["NAUSEA", "HEADACHE", "SOMNOLENCE"]
    vecs = np.eye(3, dtype=np.float32)
    linker = Linker(terms, vecs)
    mentions = ["Nausea", "sleepy"]
    mvecs = np.array([[0.0, 0.9, 0.1], [0.0, 0.1, 0.9]], dtype=np.float32)
    ranked = linker.rank(mentions, mvecs, k=2)
    assert ranked[0][0] == ("NAUSEA", 1.0)  # exact name beats a closer vector
    assert [t for t, _ in ranked[1]] == ["SOMNOLENCE", "HEADACHE"]


def test_norm_mention() -> None:
    assert norm_mention("  Bad   Headaches ") == "bad headaches"


def test_combine_with_rewrite_only_replaces_unsure_non_exact() -> None:
    from medsignal.normalization.evaluate import combine_with_rewrite

    base = [("NAUSEA", 1.0), ("DACTYLITIS", 0.55), ("HEADACHE", 0.92), ("PRIAPISM", 0.5)]
    rewritten = ["NAUSEA", "DIARRHOEA", "MIGRAINE", None]  # None = LLM said "unclear"
    exact = [True, False, False, False]
    out = combine_with_rewrite(base, rewritten, exact, threshold=0.8)
    assert out == ["NAUSEA", "DIARRHOEA", "HEADACHE", "PRIAPISM"]


def test_rewriter_uses_cache_without_calling_server(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import json

    from medsignal.normalization.rewrite import TermRewriter, build_messages

    cache = tmp_path / "c.jsonl"
    cache.write_text(
        json.dumps({"mention": "diarhea", "term": "Diarrhoea", "model": "m"})
        + "\n"
        + json.dumps({"mention": "diarhea", "term": "other", "model": "other-model"})
        + "\n",
        encoding="utf-8",
    )
    rw = TermRewriter("m", cache, host="http://127.0.0.1:9")  # unreachable: must not be called
    assert rw.rewrite(["diarhea"]) == {"diarhea": "Diarrhoea"}
    assert build_messages("x")[-1] == {"role": "user", "content": "x"}


def test_generic_pattern_matches_only_eventless_phrases() -> None:
    import re

    from medsignal.normalization.link_corpus import is_generic
    from medsignal.utils import load_config

    pat = re.compile(load_config("configs/normalization.yaml")["corpus"]["generic_pattern"])
    for m in (
        "side effects",
        "horrible side effects",
        "very bad side effects",
        "a lot of side effects",
    ):
        assert is_generic(m, pat), m
    for m in ("nausea", "stomach problems", "side effects like nausea", "skin reactions"):
        assert not is_generic(m, pat), m
