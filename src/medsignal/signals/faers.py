"""Fetch FAERS counts per active ingredient and per MedDRA PT from openFDA (cached).

Usage:
    uv run python -m medsignal.signals.faers --config configs/signals.yaml

For each ingredient with enough reviews (``faers.min_reviews``):
1. list the coded active-substance values (``activesubstancename``) on reports that mention it, and
   keep only values that *are* that ingredient set: every backslash-separated substance starts
   with one of its ingredient names (salts allowed) and every ingredient is covered. So
   "estradiol" does not pull in "drospirenone\\ethinyl estradiol" or co-medications on the report.
   (The openFDA ``generic_name`` field was tried first and dropped: it misses drugs such as
   semaglutide, listed as "ORAL SEMAGLUTIDE", and covers fewer reports; ADR-0026.)
2. count reports listing any kept value, and the top PTs on those reports.
Plus the number of reports per PT (vocabulary + all PTs seen in drug lists) and all reports.
openFDA counts reports, and a report may list several drugs (all are counted, suspect or not);
see ADR-0026 for what this means for PRR/ROR.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

import pandas as pd

from medsignal.normalization.vocab import EVENTS, PT_FIELD, client_from_config
from medsignal.signals.openfda import OpenFDAClient, OpenFDAError, quote
from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)

SUBSTANCE = "patient.drug.activesubstance.activesubstancename"


def ingredient_parts(key: str) -> list[str]:
    return [p.strip().upper() for p in key.split("/") if p.strip()]


def _part_of(piece: str, parts: list[str]) -> str | None:
    return next(
        (p for p in parts if piece == p or piece.startswith(p + " ") or piece.startswith(p + ",")),
        None,
    )


def matches_ingredient(value: str, parts: list[str]) -> bool:
    """True if a FAERS active-substance value is exactly this ingredient set (salts allowed).

    Substances are separated by a backslash ("ETHINYL ESTRADIOL\\NORGESTIMATE"); one ingredient may
    appear twice as base and salt ("ZOLPIDEM\\ZOLPIDEM TARTRATE").
    """
    pieces = [p.strip() for p in value.upper().split("\\") if p.strip()]
    hits = [_part_of(piece, parts) for piece in pieces]
    return bool(pieces) and None not in hits and set(hits) == set(parts)


_SAFE_PT = re.compile(r"^[A-Z0-9 ,()/.-]+$")


def pt_total(client: OpenFDAClient, pt: str) -> int | None:
    """Reports listing ``pt``; None if openFDA cannot search it.

    FAERS writes apostrophes as "^" ("ADDISON^S DISEASE"), which openFDA's search rejects. For such
    terms we search the words (non-exact field) and read the exact term's count from a count query:
    every report with the term matches the word search, so that count is the term's total.
    """
    if _SAFE_PT.match(pt):
        return client.total(EVENTS, f"{PT_FIELD}:{quote(pt, upper=False)}")
    words = [w for w in re.split(r"[^A-Z0-9]+", pt.upper()) if len(w) > 1]
    if not words:
        return None
    search = "patient.reaction.reactionmeddrapt:(" + " AND ".join(words) + ")"
    try:
        counts = dict(client.count(EVENTS, PT_FIELD, search=search))
    except OpenFDAError:
        return None
    # The vocabulary may spell the apostrophe as "'" while FAERS stores "^".
    return counts.get(pt, counts.get(pt.replace("'", "^")))


def drug_search_exact(values: list[str]) -> str:
    return "(" + " OR ".join(f"{SUBSTANCE}.exact:{quote(v, upper=False)}" for v in values) + ")"


def fetch_ingredient(client: OpenFDAClient, key: str, max_values: int) -> dict[str, Any]:
    parts = ingredient_parts(key)
    phrase = " AND ".join(f"{SUBSTANCE}:{quote(p)}" for p in parts)
    values = [
        v
        for v, _ in client.count(EVENTS, f"{SUBSTANCE}.exact", search=phrase, limit=1000)
        if matches_ingredient(v, parts)
    ][:max_values]
    if not values:
        return {"ingredient": key, "substance_values": [], "n_reports": 0, "pts": []}
    search = drug_search_exact(values)
    return {
        "ingredient": key,
        "substance_values": values,
        "n_reports": client.total(EVENTS, search),
        "pts": client.count(EVENTS, PT_FIELD, search=search, limit=1000),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/signals.yaml")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env()
    cfg = load_config(args.config)
    f = cfg["faers"]
    norm_cfg = load_config(cfg["normalization_config"])
    client = client_from_config(norm_cfg)
    if not client.api_key:
        log.warning("no OPENFDA_API_KEY: limited to 1,000 calls/day and 999 terms per count")

    ri = pd.read_parquet(
        (PROJECT_ROOT / cfg["drugs"]["out"]).with_name("review_ingredients.parquet")
    )
    counts = ri["ingredient_key"].dropna().value_counts()
    ingredients = counts[counts >= int(f["min_reviews"])].index.tolist()
    log.info("%s ingredients with >= %s reviews", len(ingredients), f["min_reviews"])

    drugs, drug_pt = [], []
    for i, key in enumerate(ingredients, 1):
        r = fetch_ingredient(client, key, int(f["max_generic_values"]))
        drugs.append(
            {
                "ingredient": key,
                "reviews": int(counts[key]),
                "n_reports": r["n_reports"],
                "substance_values": r["substance_values"],
            }
        )
        drug_pt += [{"ingredient": key, "pt": pt, "a": n} for pt, n in r["pts"]]
        if i % 50 == 0:
            log.info("%s/%s ingredients (%s live calls)", i, len(ingredients), client.live_calls)

    vocab = pd.read_parquet(PROJECT_ROOT / norm_cfg["vocab"]["out"])["pt"]
    pts = sorted(set(vocab) | {r["pt"] for r in drug_pt})
    pt_rows = []
    for i, pt in enumerate(pts, 1):
        pt_rows.append({"pt": pt, "n_reports": pt_total(client, pt)})
        if i % 1000 == 0:
            log.info("%s/%s PT totals (%s live calls)", i, len(pts), client.live_calls)

    out = PROJECT_ROOT / f["out_dir"]
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(drugs).to_parquet(out / "faers_drugs.parquet", index=False)
    pd.DataFrame(drug_pt).to_parquet(out / "faers_drug_pt.parquet", index=False)
    pd.DataFrame(pt_rows).to_parquet(out / "faers_pt.parquet", index=False)
    n_total = client.total(EVENTS)
    report = {
        "ingredients": len(ingredients),
        "ingredients_found_in_faers": int(sum(d["n_reports"] > 0 for d in drugs)),
        "pts_with_totals": sum(r["n_reports"] is not None for r in pt_rows),
        "pts_without_totals": [r["pt"] for r in pt_rows if r["n_reports"] is None],
        "faers_reports_total": n_total,
        "openfda_last_updated": client.get(EVENTS, {"limit": 1})["meta"].get("last_updated"),
        "live_openfda_calls": client.live_calls,
        "meta": {
            "config": args.config,
            "git_sha": git_sha(),
            "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        },
    }
    rp = PROJECT_ROOT / f["report"]
    rp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    log.info(
        "FAERS: %s/%s ingredients found", report["ingredients_found_in_faers"], len(ingredients)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
