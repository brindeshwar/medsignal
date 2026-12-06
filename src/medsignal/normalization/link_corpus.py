"""Link every extracted mention in the corpus to a MedDRA PT.

Usage:
    uv run --extra gpu python -m medsignal.normalization.link_corpus --config configs/normalization.yaml

Each unique (normalised) mention string is linked once: exact PT name, else SapBERT nearest PT.
If the CADEC dev evaluation selected an LLM-rewrite threshold, strings below it are rewritten by the
LLM and re-linked, but only strings seen at least ``corpus.rewrite_min_count`` times (the LLM runs at
~1 string/s; rarer strings keep the SapBERT link). Generic phrases that name no event
("side effects") are dropped. Writes ``data/processed/normalization/mentions_pt.parquet``.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from datetime import UTC, datetime

import pandas as pd

from medsignal.normalization.evaluate import combine_with_rewrite, rewritten_links
from medsignal.normalization.link import Linker, SapBertEncoder, norm_mention
from medsignal.normalization.rewrite import TermRewriter
from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)


def is_generic(mention: str, pattern: re.Pattern[str]) -> bool:
    return bool(pattern.fullmatch(mention))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/normalization.yaml")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env()
    import torch

    cfg = load_config(args.config)
    lk, cc = cfg["linker"], cfg["corpus"]
    vocab = pd.read_parquet(PROJECT_ROOT / cfg["vocab"]["out"])
    terms = vocab["pt"].tolist()
    mentions = pd.read_parquet(
        PROJECT_ROOT / cc["mentions"], columns=["review_id", "start", "end", "text"]
    )
    mentions["mention"] = mentions["text"].map(norm_mention)
    generic = re.compile(cc["generic_pattern"])
    mentions["generic"] = mentions["mention"].map(lambda m: is_generic(m, generic))
    freq = mentions.loc[~mentions["generic"], "mention"].value_counts()
    strings = freq.index.tolist()
    log.info("%s mentions, %s unique non-generic strings", len(mentions), len(strings))

    device = "cuda" if torch.cuda.is_available() else "cpu"
    enc = SapBertEncoder(
        lk["model"],
        device=device,
        batch_size=int(lk["batch_size"]),
        max_length=int(lk["max_length"]),
    )
    linker = Linker(terms, enc.encode([norm_mention(t) for t in terms]))
    base = [r[0] for r in linker.rank(strings, enc.encode(strings), k=1)]
    pred = [pt for pt, _ in base]

    dev = json.loads(
        (PROJECT_ROOT / cfg["evaluation"]["report_dir"] / "cadec_dev.json").read_text()
    )
    rw_info = dev.get("rewrite")
    n_rewritten = 0
    if cfg["rewrite"]["enabled"] and rw_info and float(rw_info["threshold"]) > 0:
        tau = float(rw_info["threshold"])
        eligible = [
            i
            for i, (s, (_, sim)) in enumerate(zip(strings, base, strict=True))
            if sim < tau and freq[s] >= int(cc["rewrite_min_count"]) and not linker.is_exact(s)
        ]
        log.info(
            "rewriting %s strings below %.2f seen >= %s times",
            len(eligible),
            tau,
            cc["rewrite_min_count"],
        )
        rewriter = TermRewriter(cfg["rewrite"]["model"], PROJECT_ROOT / cfg["rewrite"]["cache"])
        sub = [strings[i] for i in eligible]
        rw, _ = rewritten_links(sub, rewriter, linker, enc, 1)
        new = combine_with_rewrite([base[i] for i in eligible], rw, [False] * len(sub), tau)
        for i, pt in zip(eligible, new, strict=True):
            n_rewritten += pt != pred[i]
            pred[i] = pt

    link = pd.DataFrame({"mention": strings, "pt": pred, "sapbert_score": [s for _, s in base]})
    out = mentions.merge(link, on="mention", how="left")
    out_path = PROJECT_ROOT / cc["out"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out[
        ["review_id", "start", "end", "text", "mention", "generic", "pt", "sapbert_score"]
    ].to_parquet(out_path, index=False)
    report = {
        "mentions": len(out),
        "generic_mentions_dropped": int(out["generic"].sum()),
        "unique_strings": len(strings),
        "strings_changed_by_rewrite": n_rewritten,
        "distinct_pts": int(out["pt"].nunique()),
        "top_pts": out["pt"].value_counts().head(25).to_dict(),
        "meta": {
            "git_sha": git_sha(),
            "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        },
    }
    (PROJECT_ROOT / cc["report"]).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    log.info("linked %s mentions to %s PTs", len(out), report["distinct_pts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
