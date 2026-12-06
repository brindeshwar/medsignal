"""Score normalisation against expert concept codes without the licensed MedDRA dictionary.

CADEC experts gave each ADR mention a MedDRA code. We predict a PT *name*, and cannot map codes to
names without the licensed dictionary, so we compare the two groupings instead (ADR-0024): mentions
the experts coded the same should get the same PT (recall), and mentions given the same PT should
share an expert code (precision). B-cubed precision/recall (Bagga & Baldwin 1998) average this per
mention. Caveat: CADEC codes are partly Lowest Level Terms, and two LLTs under one PT are a correct
merge for us but count against precision, so precision is a lower bound.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import numpy as np


def bcubed_items(gold: Sequence[str], pred: Sequence[str]) -> tuple[np.ndarray, np.ndarray]:
    """Per-mention B-cubed precision and recall (computed against the full set)."""
    if len(gold) != len(pred):
        raise ValueError("gold and pred must have the same length")
    pair = Counter(zip(gold, pred, strict=True))
    g, p = Counter(gold), Counter(pred)
    prec = np.array([pair[(a, b)] / p[b] for a, b in zip(gold, pred, strict=True)], dtype=float)
    rec = np.array([pair[(a, b)] / g[a] for a, b in zip(gold, pred, strict=True)], dtype=float)
    return prec, rec


def _f1(p: float, r: float) -> float:
    return 2 * p * r / (p + r) if p + r else 0.0


def bcubed(gold: Sequence[str], pred: Sequence[str]) -> dict[str, float]:
    """B-cubed precision, recall and F1 of a predicted clustering against gold labels."""
    if not gold and not pred:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "n": 0}
    prec, rec = bcubed_items(gold, pred)
    p, r = float(prec.mean()), float(rec.mean())
    return {"precision": p, "recall": r, "f1": _f1(p, r), "n": len(gold)}


def bcubed_ci(
    gold: Sequence[str],
    pred: Sequence[str],
    groups: Sequence[str],
    n_boot: int = 1000,
    seed: int = 0,
) -> dict[str, float]:
    """95% bootstrap CI of B-cubed F1, resampling whole documents (``groups``).

    Per-mention scores are computed once on the full set and their means are resampled.
    Recomputing B-cubed on each resample is biased upwards (a document drawn twice forms clusters
    with its own copy), which put the point estimate outside its own interval.
    """
    prec, rec = bcubed_items(gold, pred)
    rng = np.random.default_rng(seed)
    by_group: dict[str, list[int]] = {}
    for i, grp in enumerate(groups):
        by_group.setdefault(grp, []).append(i)
    members = [np.array(v) for v in by_group.values()]
    scores = []
    for _ in range(n_boot):
        idx = np.concatenate([members[k] for k in rng.choice(len(members), len(members))])
        scores.append(_f1(float(prec[idx].mean()), float(rec[idx].mean())))
    lo, hi = np.percentile(scores, [2.5, 97.5])
    return {"f1_lo": float(lo), "f1_hi": float(hi), "n_boot": n_boot}
