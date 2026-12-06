"""Build the target vocabulary: MedDRA Preferred Terms as they appear in FAERS (via openFDA).

Usage:
    uv run python -m medsignal.normalization.vocab --config configs/normalization.yaml

The licensed MedDRA dictionary is not needed: FAERS (public domain) reports reactions as MedDRA PT
names, and those are the terms our mentions must be compared with (ADR-0007, ADR-0024).
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from typing import Any

import pandas as pd

from medsignal.signals.openfda import OpenFDAClient, quote
from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)

EVENTS = "/drug/event.json"
PT_FIELD = "patient.reaction.reactionmeddrapt.exact"
CLASS_FIELD = "patient.drug.openfda.pharm_class_epc.exact"


def client_from_config(cfg: dict[str, Any]) -> OpenFDAClient:
    o = cfg["openfda"]
    return OpenFDAClient(
        cache_dir=PROJECT_ROOT / o["cache_dir"],
        base_url=o["base_url"],
        min_interval_s=float(o["min_interval_s"]),
    )


def merge_term_lists(lists: dict[str, list[tuple[str, int]]], global_name: str) -> pd.DataFrame:
    """One row per PT: global FAERS count (if in the global top list) and how many lists hold it."""
    rows: dict[str, dict[str, Any]] = {}
    for name, terms in lists.items():
        for term, n in terms:
            row = rows.setdefault(term, {"pt": term, "global_count": None, "n_lists": 0})
            row["n_lists"] += 1
            if name == global_name:
                row["global_count"] = n
    df = pd.DataFrame(list(rows.values()), columns=["pt", "global_count", "n_lists"])
    df["global_count"] = df["global_count"].astype("Int64")
    return df.sort_values(["n_lists", "pt"], ascending=[False, True]).reset_index(drop=True)


def build_vocab(client: OpenFDAClient, n_classes: int) -> tuple[pd.DataFrame, dict[str, Any]]:
    lists: dict[str, list[tuple[str, int]]] = {"__global__": client.count(EVENTS, PT_FIELD)}
    classes = client.count(EVENTS, CLASS_FIELD)[:n_classes]
    for i, (cls, _) in enumerate(classes, 1):
        lists[cls] = client.count(
            EVENTS, PT_FIELD, search=f"{CLASS_FIELD}:{quote(cls, upper=False)}"
        )
        if i % 25 == 0:
            log.info("%s/%s classes", i, len(classes))
    vocab = merge_term_lists(lists, "__global__")
    report = {
        "pts": len(vocab),
        "in_global_top_list": int(vocab["global_count"].notna().sum()),
        "classes_queried": len(classes),
        "faers_reports_total": client.total(EVENTS),
        "live_openfda_calls": client.live_calls,
    }
    return vocab, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/normalization.yaml")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env()
    cfg = load_config(args.config)
    v = cfg["vocab"]
    vocab, report = build_vocab(client_from_config(cfg), int(v["n_classes"]))
    out = PROJECT_ROOT / v["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    vocab.to_parquet(out, index=False)
    report["meta"] = {
        "config": args.config,
        "git_sha": git_sha(),
        "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    rp = PROJECT_ROOT / v["report"]
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    log.info("%s PTs -> %s", len(vocab), out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
