"""Evaluate mention -> PT linking on CADEC against the experts' MedDRA codes (ADR-0024).

Usage:
    uv run --extra gpu python -m medsignal.normalization.evaluate --config configs/normalization.yaml

Uses CADEC ADR mentions with exactly one expert code. Compares systems with B-cubed
precision/recall/F1 of the induced grouping: ``string`` (identical lower-cased text = same concept),
``exact`` (exact PT name match, else the string) and ``sapbert`` (nearest PT by SapBERT). Writes
``reports/normalization/cadec_{dev,test}.json``. Method choices are made on dev only.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from medsignal.evaluation.external import GoldDoc, load_cadec
from medsignal.evaluation.normalization import bcubed, bcubed_ci
from medsignal.normalization.link import Linker, SapBertEncoder, frequency_prior, norm_mention
from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)


def cadec_mentions(docs: list[GoldDoc]) -> pd.DataFrame:
    """One row per ADR mention with exactly one expert MedDRA code (discontinuous parts joined)."""
    rows = []
    for d in docs:
        for span, codes in zip(d.ades, d.meddra, strict=True):
            if len(codes) != 1:
                continue
            text = " ".join(d.text[a:b] for a, b in span.parts)
            rows.append({"doc_id": d.doc_id, "text": text, "code": codes[0]})
    return pd.DataFrame(rows, columns=["doc_id", "text", "code"])


def score(df: pd.DataFrame, pred: list[str], n_boot: int, seed: int) -> dict[str, Any]:
    """B-cubed vs expert codes; ``n_boot=0`` skips the CI (used inside the dev grid)."""
    gold = df["code"].tolist()
    out: dict[str, Any] = {k: round(v, 4) for k, v in bcubed(gold, pred).items()}
    if n_boot:
        ci = bcubed_ci(gold, pred, df["doc_id"].tolist(), n_boot, seed)
        out.update({k: round(v, 4) if isinstance(v, float) else v for k, v in ci.items()})
    out["predicted_clusters"] = len(set(pred))
    return out


def evaluate_split(
    df: pd.DataFrame, linker: Linker, vectors: np.ndarray, k: int, n_boot: int, seed: int
) -> dict[str, Any]:
    texts = [norm_mention(t) for t in df["text"]]
    top1 = [r[0][0] for r in linker.rank(texts, vectors, k=k)]
    hits = [linker.is_exact(t) for t in texts]
    exact = [p if h else f"str:{t}" for p, t, h in zip(top1, texts, hits, strict=True)]
    return {
        "mentions": len(df),
        "unique_codes": int(df["code"].nunique()),
        "exact_name_match_rate": round(sum(hits) / max(len(df), 1), 4),
        "systems": {
            "string": score(df, texts, n_boot, seed),
            "exact": score(df, exact, n_boot, seed),
            "sapbert": score(df, top1, n_boot, seed),
        },
        "_pred": top1,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/normalization.yaml")
    parser.add_argument("--device", default=None)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env()
    import torch

    cfg = load_config(args.config)
    ev, lk = cfg["evaluation"], cfg["linker"]
    ext = load_config(ev["external_config"])
    docs = load_cadec(PROJECT_ROOT / ext["cadec"]["root"])
    split = pd.read_csv(PROJECT_ROOT / ext["cadec"]["split_out"]).set_index("doc_id")["split"]
    vocab = pd.read_parquet(PROJECT_ROOT / cfg["vocab"]["out"])
    terms = vocab["pt"].tolist()

    device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")
    enc = SapBertEncoder(
        lk["model"],
        device=device,
        batch_size=int(lk["batch_size"]),
        max_length=int(lk["max_length"]),
    )
    term_vecs = enc.encode([norm_mention(t) for t in terms])
    prior = frequency_prior(vocab["n_lists"].to_numpy())
    seed, k, n_boot = int(cfg["seed"]), int(lk["k"]), int(ev["n_boot"])
    data = {}
    for name in ("dev", "test"):
        df = cadec_mentions([d for d in docs if split.get(d.doc_id) == name])
        data[name] = (df, enc.encode([norm_mention(t) for t in df["text"]]))

    # Prior weight: chosen on dev only (max SapBERT B-cubed F1; ties -> smaller weight).
    grid = {}
    for w in [float(x) for x in lk["prior_weights"]]:
        dev_df, dev_vecs = data["dev"]
        r = evaluate_split(dev_df, Linker(terms, term_vecs, prior, w), dev_vecs, k, 0, seed)
        grid[w] = r["systems"]["sapbert"]["f1"]
    best_w = sorted(grid, key=lambda w: (-grid[w], w))[0]
    log.info("dev prior-weight grid %s -> %s", grid, best_w)

    out_dir = PROJECT_ROOT / ev["report_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    pred_dir = PROJECT_ROOT / cfg["vocab"]["out"]
    for name, (df, vecs) in data.items():
        base = evaluate_split(df, Linker(terms, term_vecs, prior, 0.0), vecs, k, n_boot, seed)
        tuned = evaluate_split(df, Linker(terms, term_vecs, prior, best_w), vecs, k, n_boot, seed)
        report = {
            "split": name,
            "vocab_pts": len(terms),
            "mentions": tuned["mentions"],
            "unique_codes": tuned["unique_codes"],
            "exact_name_match_rate": tuned["exact_name_match_rate"],
            "prior_weight": best_w,
            "prior_weight_grid_dev_f1": {str(w): f for w, f in grid.items()},
            "systems": {
                **base["systems"],
                "sapbert_prior": tuned["systems"]["sapbert"],
            },
            "meta": {
                "model": lk["model"],
                "git_sha": git_sha(),
                "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            },
        }
        (out_dir / f"cadec_{name}.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        pd.DataFrame(
            {
                "doc_id": df["doc_id"],
                "text": df["text"],
                "code": df["code"],
                "pred_sapbert": base["_pred"],
                "pred_sapbert_prior": tuned["_pred"],
            }
        ).to_csv(pred_dir.parent / f"cadec_{name}_pred.csv", index=False)
        s = report["systems"]
        log.info(
            "%s: B3-F1 string %.3f | sapbert %.3f | sapbert+prior %.3f",
            name,
            s["string"]["f1"],
            s["sapbert"]["f1"],
            s["sapbert_prior"]["f1"],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
