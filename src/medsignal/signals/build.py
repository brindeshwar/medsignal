"""Build signal tables: PRR/ROR from reviews and from FAERS, plus a drug-label check.

Usage:
    uv run python -m medsignal.signals.build --config configs/signals.yaml

Per active ingredient (ADR-0025) with >= ``faers.min_reviews`` reviews and per MedDRA PT:
- reviews: units = reviews resolved to one ingredient; event = the review mentions the PT
  (generic phrases dropped). PRR/ROR against all other resolved reviews.
- FAERS: units = reports; a = reports listing the ingredient and the PT (from the drug's top-PT
  list), n_drug = reports listing the ingredient, n_event = reports listing the PT, N = all reports.
- label: does the current FDA label's adverse-reactions / warnings text name the PT? (string match
  with British -> American spelling variants; an approximation, see ADR-0026).
A "review-only" row has a review signal but no FAERS signal; "not on label" rows are leads for a
human to read, never findings (AGENTS.md §7.6).
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

import pandas as pd

from medsignal.normalization.vocab import client_from_config
from medsignal.signals.disproportionality import contingency, disproportionality
from medsignal.signals.faers import ingredient_parts
from medsignal.signals.openfda import OpenFDAClient, quote
from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)

LABEL_SECTIONS = (
    "adverse_reactions",
    "warnings_and_cautions",
    "warnings",
    "boxed_warning",
    "precautions",
)
# MedDRA uses British spelling; US labels do not.
_SPELLING = [("oe", "e"), ("ae", "e"), ("aemia", "emia"), ("our", "or"), ("isation", "ization")]


def spelling_variants(term: str) -> set[str]:
    """Lower-case term plus American-spelling variants (oedema -> edema, diarrhoea -> diarrhea)."""
    t = term.lower().replace("^", "'")
    out = {t}
    for a, b in _SPELLING:
        out |= {v.replace(a, b) for v in out}
    return out


def on_label(pt: str, label_text: str) -> bool:
    text = " " + re.sub(r"\s+", " ", label_text.lower()) + " "
    return any(
        re.search(r"(?<![a-z])" + re.escape(v) + r"(?![a-z])", text) for v in spelling_variants(pt)
    )


def fetch_label(client: OpenFDAClient, ingredient: str) -> dict[str, Any]:
    """Most recent openFDA label whose generic name is exactly this ingredient set ({} if none)."""
    parts = ingredient_parts(ingredient)
    search = " AND ".join(f"openfda.generic_name:{quote(p)}" for p in parts)
    res = client.get(
        "/drug/label.json", {"search": search, "limit": 5, "sort": "effective_time:desc"}
    )
    for label in res.get("results", []):
        names = " ".join(label.get("openfda", {}).get("generic_name", [])).upper()
        if all(p in names for p in parts) and (" AND " in names) == (len(parts) > 1):
            found: dict[str, Any] = label
            return found
    return {}


def fetch_label_text(client: OpenFDAClient, ingredient: str) -> str:
    """Adverse-reaction and warning sections of the most recent label for the ingredient."""
    label = fetch_label(client, ingredient)
    return " ".join(" ".join(label.get(s, [])) for s in LABEL_SECTIONS)


def review_signals(
    mentions: pd.DataFrame, review_ing: pd.DataFrame, ingredients: list[str]
) -> pd.DataFrame:
    units = review_ing.dropna().rename(columns={"review_id": "unit", "ingredient_key": "drug"})
    ev = mentions.loc[~mentions["generic"], ["review_id", "pt"]].dropna()
    ev = ev.rename(columns={"review_id": "unit", "pt": "event"})
    t = contingency(units, ev)
    t = t[t["drug"].isin(ingredients)].reset_index(drop=True)
    stats = disproportionality(t["a"], t["b"], t["c"], t["d"])
    t = pd.concat([t, stats.drop(columns=["a"])], axis=1)
    t["review_rate"] = t["a"] / t["n_drug"]
    return t.rename(columns={"drug": "ingredient", "event": "pt"})


def faers_signals(
    drugs: pd.DataFrame, drug_pt: pd.DataFrame, pt_tot: pd.DataFrame, n_total: int
) -> pd.DataFrame:
    t = drug_pt.merge(drugs[["ingredient", "n_reports"]], on="ingredient").rename(
        columns={"n_reports": "n_drug"}
    )
    t = t.merge(pt_tot.rename(columns={"n_reports": "n_event"}), on="pt", how="left")
    t = t.dropna(subset=["n_event"])
    t = t[t["n_drug"] > 0].copy()
    t["b"] = t["n_drug"] - t["a"]
    t["c"] = (t["n_event"] - t["a"]).clip(lower=0)
    t["d"] = n_total - t["n_drug"] - t["c"]
    stats = disproportionality(t["a"], t["b"], t["c"], t["d"])
    return pd.concat([t.reset_index(drop=True), stats.drop(columns=["a"])], axis=1)


def compare(rev: pd.DataFrame, fa: pd.DataFrame, labels: dict[str, str]) -> pd.DataFrame:
    cols = [
        "ingredient",
        "pt",
        "a",
        "n_drug",
        "review_rate",
        "prr",
        "prr_lo",
        "ror",
        "ror_lo",
        "signal_evans",
    ]
    r = (
        rev[cols]
        .add_prefix("rev_")
        .rename(columns={"rev_ingredient": "ingredient", "rev_pt": "pt"})
    )
    f = fa[["ingredient", "pt", "a", "prr", "prr_lo", "ror_lo", "signal_evans"]].add_prefix(
        "faers_"
    )
    f = f.rename(columns={"faers_ingredient": "ingredient", "faers_pt": "pt"})
    m = r.merge(f, on=["ingredient", "pt"], how="left")
    m["faers_in_top_list"] = m["faers_a"].notna()
    m["faers_signal_evans"] = m["faers_signal_evans"].astype("boolean").fillna(False)
    m["label_available"] = m["ingredient"].map(lambda i: bool(labels.get(i)))
    m["on_label"] = [
        on_label(pt, labels.get(ing, "")) if labels.get(ing) else pd.NA
        for ing, pt in zip(m["ingredient"], m["pt"], strict=True)
    ]
    m["review_only"] = m["rev_signal_evans"] & ~m["faers_signal_evans"]
    return m


def case_study(m: pd.DataFrame, ingredient: str, pts: list[str]) -> list[dict[str, Any]]:
    rows = m[(m["ingredient"] == ingredient) & (m["pt"].isin(pts))]
    keep = [
        "pt",
        "rev_a",
        "rev_n_drug",
        "rev_prr",
        "rev_prr_lo",
        "rev_signal_evans",
        "faers_a",
        "faers_prr",
        "faers_prr_lo",
        "faers_signal_evans",
        "on_label",
    ]
    out = rows[keep].sort_values("rev_a", ascending=False)
    records: list[dict[str, Any]] = json.loads(out.to_json(orient="records"))
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/signals.yaml")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env()
    cfg = load_config(args.config)
    norm_cfg = load_config(cfg["normalization_config"])
    sd = PROJECT_ROOT / cfg["faers"]["out_dir"]
    mentions = pd.read_parquet(
        PROJECT_ROOT / norm_cfg["corpus"]["out"], columns=["review_id", "pt", "generic"]
    )
    review_ing = pd.read_parquet(sd / "review_ingredients.parquet")
    drugs = pd.read_parquet(sd / "faers_drugs.parquet")
    ingredients = drugs["ingredient"].tolist()
    faers_meta = json.loads((PROJECT_ROOT / cfg["faers"]["report"]).read_text(encoding="utf-8"))

    rev = review_signals(mentions, review_ing, ingredients)
    fa = faers_signals(
        drugs,
        pd.read_parquet(sd / "faers_drug_pt.parquet"),
        pd.read_parquet(sd / "faers_pt.parquet").dropna(),
        int(faers_meta["faers_reports_total"]),
    )
    client = client_from_config(norm_cfg)
    labels = {i: fetch_label_text(client, i) for i in ingredients}
    m = compare(rev, fa, labels)

    rev.to_parquet(sd / "review_signals.parquet", index=False)
    fa.to_parquet(sd / "faers_signals.parquet", index=False)
    m.to_parquet(sd / "signal_comparison.parquet", index=False)

    sig = m[m["rev_signal_evans"]]
    cs = cfg["case_study"]
    report = {
        "ingredients": len(ingredients),
        "ingredients_with_label_text": int(sum(bool(v) for v in labels.values())),
        "review_drug_pt_pairs": len(rev),
        "review_signals_evans": int(rev["signal_evans"].sum()),
        "faers_drug_pt_pairs": len(fa),
        "faers_signals_evans": int(fa["signal_evans"].sum()),
        "review_signals_also_faers_signal": int(sig["faers_signal_evans"].sum()),
        "review_signals_in_faers_top_list": int(sig["faers_in_top_list"].sum()),
        "review_signals_on_label": int((sig["on_label"] == True).sum()),  # noqa: E712
        "review_signals_with_label_checked": int(sig["on_label"].notna().sum()),
        "case_study": {
            "ingredient": cs["ingredient"],
            "rows": case_study(m, cs["ingredient"], cs["pts"]),
        },
        "meta": {
            "config": args.config,
            "git_sha": git_sha(),
            "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "faers_last_updated": faers_meta.get("openfda_last_updated"),
        },
    }
    (PROJECT_ROOT / cfg["signals_report"]).write_text(
        json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8", newline="\n"
    )
    log.info(
        "review signals %s (also FAERS %s, on label %s/%s)",
        report["review_signals_evans"],
        report["review_signals_also_faers_signal"],
        report["review_signals_on_label"],
        report["review_signals_with_label_checked"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
