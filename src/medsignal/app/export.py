"""Build the evidence-explorer bundle: per-drug JSON files the Rust server loads at start-up.

Usage:
    uv run python -m medsignal.app.export --config configs/app.yaml

Everything the app shows is precomputed here from Phase 3-4 outputs, so the server does no
modelling and every number traces back to a parquet table or report in this repository.

Review quotes (ADR-0028): only text that may be redistributed is quoted. DrugRev is CC BY 4.0; the
UCI Drugs.com copy is "do not redistribute" (docs/DATA.md). A review found in both sources carries
the UCI text, so its snippet is shown only if the same letters and digits appear in a DrugRev
review from the same date.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import shutil
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from medsignal.data.clean import load_drugrev, match_key
from medsignal.utils import PROJECT_ROOT, git_sha, load_config

log = logging.getLogger(__name__)

DISCLAIMER = (
    "Research prototype, not medical advice. Numbers describe what people wrote in online drug "
    "reviews and what was reported to FDA FAERS. Neither shows that a drug causes an effect. "
    "Do not change or stop a medicine without talking to a clinician."
)
ATTRIBUTION = (
    "Review quotes: DrugRev dataset (Mendeley Data, doi:10.17632/64cc5w5dxy.1, CC BY 4.0), "
    "reviews originally posted on Drugs.com. Adverse event reports: FDA FAERS via openFDA. "
    "Drug classes: NLM RxClass (FDA Established Pharmacologic Class)."
)
_SENT_END = re.compile(r"[.!?](\s|$)")


def slugify(key: str) -> str:
    """URL-safe id for an ingredient key ("ethinyl estradiol / norgestimate" -> "ethinyl-...")."""
    return re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")


def snippet(text: str, start: int, end: int, max_chars: int) -> tuple[str, int, int]:
    """Sentence(s) around ``text[start:end]``, at most ~``max_chars``; returns (snippet, hl_s, hl_e).

    Expands to the enclosing sentence, then trims to a window centred on the mention; "..." marks
    cut ends. Highlight offsets are relative to the returned snippet.
    """
    left = 0
    for m in _SENT_END.finditer(text, 0, start):
        left = m.end()
    nxt = _SENT_END.search(text, end)
    right = nxt.end() if nxt else len(text)
    if right - left > max_chars:
        pad = max(0, (max_chars - (end - start)) // 2)
        left = max(left, start - pad)
        right = min(right, end + pad)
        while left > 0 and left < start and not text[left - 1].isspace():
            left += 1
        while right < len(text) and right > end and not text[right].isspace():
            right -= 1
    body = text[left:right].strip()
    lead = len(text[left:right]) - len(text[left:right].lstrip())
    prefix = "..." if left > 0 and not _ends_sentence(text[:left]) else ""
    suffix = "..." if right < len(text) and not _ends_sentence(text[:right]) else ""
    hs = len(prefix) + (start - left - lead)
    return prefix + body + suffix, hs, hs + (end - start)


def _ends_sentence(prefix: str) -> bool:
    return prefix.rstrip()[-1:] in {".", "!", "?"} or not prefix.strip()


def drugrev_keys_by_date(drugrev: pd.DataFrame) -> dict[str, list[str]]:
    """Date (YYYY-MM-DD) -> letters-and-digits keys of DrugRev texts posted that day."""
    keys: dict[str, list[str]] = defaultdict(list)
    for d, t in zip(drugrev["date"].dt.strftime("%Y-%m-%d"), drugrev["text"], strict=True):
        keys[d].append(match_key(t))
    return keys


def quotable(
    source: str, date: str, snip: str, allowed: set[str], drugrev_keys: dict[str, list[str]]
) -> bool:
    """True if the snippet comes from redistributable text (see module docstring)."""
    if source in allowed:
        return True
    if source != "both":
        return False
    k = match_key(snip)
    return bool(k) and any(k in t for t in drugrev_keys.get(date, ()))


def pick_quotes(
    hits: pd.DataFrame,
    k: int,
    max_chars: int,
    allowed: set[str],
    drugrev_keys: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Up to ``k`` quotes for one drug-PT, one per review, most-liked reviews first.

    ``hits``: review_id, start, end, text (review), source, date, rating, helpful_count.
    """
    hits = hits.sort_values(["helpful_count", "review_id"], ascending=[False, True])
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for h in hits.itertuples(index=False):
        if h.review_id in seen:
            continue
        snip, hs, he = snippet(h.text, int(h.start), int(h.end), max_chars)
        date = h.date.strftime("%Y-%m-%d")
        if not quotable(h.source, date, snip, allowed, drugrev_keys):
            continue
        seen.add(h.review_id)
        out.append({"text": snip, "hl": [hs, he], "rating": int(h.rating), "date": date[:7]})
        if len(out) == k:
            break
    return out


def _num(x: Any) -> Any:
    """JSON-safe scalar: NaN/NA -> None, numpy -> Python, floats rounded to 4 significant places."""
    if x is None or x is pd.NA or (isinstance(x, float) and np.isnan(x)):
        return None
    if isinstance(x, np.bool_ | bool):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.floating | float):
        return float(f"{float(x):.4g}")
    return x


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    return [{c: _num(v) for c, v in row.items()} for row in df.to_dict(orient="records")]


def evaluation(reports: Path) -> dict[str, Any]:
    """Headline model-quality numbers (CADEC test) for the method page, read from saved reports."""
    comp = json.loads((reports / "student" / "comparison.json").read_text(encoding="utf-8"))
    norm = json.loads((reports / "normalization" / "cadec_test.json").read_text(encoding="utf-8"))
    st, te, gl = comp["student"]["test"], comp["teacher"]["test"], comp["gliner"]["test"]
    sy = norm["systems"]
    return {
        "span_relaxed_f1": {
            "student_mean": st["relaxed_f1"]["mean"],
            "student_std": st["relaxed_f1"]["std"],
            "student_seeds": st["relaxed_f1"]["n_runs"],
            "teacher": te["relaxed_f1"],
            "gliner_zero_shot": gl["relaxed_f1"],
            "student_docs_per_second": st["docs_per_second"]["mean"],
            "teacher_docs_per_second": te["docs_per_second"],
        },
        "normalisation_b3_f1": {
            k: {"f1": sy[k]["f1"], "lo": sy[k]["f1_lo"], "hi": sy[k]["f1_hi"]}
            for k in ("string", "sapbert", "sapbert_rewrite")
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/app.yaml")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = load_config(args.config)
    scfg = load_config(cfg["signals_config"])
    dcfg = load_config(cfg["data_config"])
    ncfg = load_config(cfg["normalization_config"])
    sd = PROJECT_ROOT / scfg["faers"]["out_dir"]
    out_dir = PROJECT_ROOT / cfg["out_dir"]
    min_a, k_quotes = int(cfg["min_review_mentions"]), int(cfg["quotes_per_pt"])
    max_chars, faers_top = int(cfg["quote_max_chars"]), int(cfg["faers_top"])
    allowed = set(cfg["quote_sources"])

    comp = pd.read_parquet(sd / "signal_comparison.parquet")
    comp = comp[comp["rev_a"] >= min_a]
    faers = pd.read_parquet(sd / "faers_signals.parquet")
    rev_hi = pd.read_parquet(sd / "review_signals.parquet", columns=["ingredient", "pt", "prr_hi"])
    comp = comp.merge(
        rev_hi.rename(columns={"prr_hi": "rev_prr_hi"}), on=["ingredient", "pt"], how="left"
    ).merge(
        faers[["ingredient", "pt", "prr_hi"]].rename(columns={"prr_hi": "faers_prr_hi"}),
        on=["ingredient", "pt"],
        how="left",
    )
    stop_drug = pd.read_parquet(sd / "stop_profiles_drug.parquet").set_index("ingredient")
    stop_cls = pd.read_parquet(sd / "stop_profiles_class.parquet")
    names = pd.read_parquet(sd / "drug_ingredients.parquet").dropna(subset=["ingredient_key"])
    ri = pd.read_parquet(sd / "review_ingredients.parquet").dropna()
    ri = ri[ri["ingredient_key"].isin(stop_drug.index)]
    labels = pd.read_parquet(
        PROJECT_ROOT / scfg["stop_profiles"]["labels"],
        columns=["review_id", "effectiveness", "rating"],
    ).merge(ri, on="review_id")
    reviews = pd.read_parquet(
        PROJECT_ROOT / cfg["reviews"],
        columns=["review_id", "text", "source", "date", "rating", "helpful_count"],
    )
    mentions = pd.read_parquet(
        PROJECT_ROOT / ncfg["corpus"]["out"], columns=["review_id", "start", "end", "pt", "generic"]
    )
    mentions = mentions[~mentions["generic"]].dropna(subset=["pt"]).merge(ri, on="review_id")
    mentions = mentions.merge(
        comp[["ingredient", "pt"]], left_on=["ingredient_key", "pt"], right_on=["ingredient", "pt"]
    ).merge(reviews, on="review_id")
    drugrev = load_drugrev(PROJECT_ROOT / dcfg["paths"]["raw"] / "drugrev" / "DrugReviews.csv")
    drugrev_keys = drugrev_keys_by_date(drugrev)
    log.info("%s drug-PT rows, %s candidate mentions", len(comp), len(mentions))

    if out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "drugs").mkdir(parents=True)

    hits_by_pair = dict(tuple(mentions.groupby(["ingredient", "pt"], sort=False)))
    aliases = names.groupby("ingredient_key")["name"].apply(lambda s: sorted(set(s)))
    eff = labels.groupby("ingredient_key")["effectiveness"].value_counts(normalize=True)
    rating = labels.groupby("ingredient_key")["rating"].mean()
    stop_cols = [c for c in stop_drug.columns if c not in ("epc", "top_quit_pts")]

    index: list[dict[str, Any]] = []
    n_quotes = n_rows_quoted = 0
    for key, rows in comp.groupby("ingredient", sort=True):
        slug = slugify(str(key))
        rows = rows.sort_values(["rev_signal_evans", "rev_a"], ascending=False)
        table = []
        for r in _records(rows.drop(columns=["ingredient"])):
            hits = hits_by_pair.get((key, r["pt"]))
            q = (
                []
                if hits is None
                else pick_quotes(hits, k_quotes, max_chars, allowed, drugrev_keys)
            )
            n_quotes += len(q)
            n_rows_quoted += bool(q)
            table.append({**r, "quotes": q})
        f = faers[(faers["ingredient"] == key) & faers["signal_evans"]]
        f = f.nlargest(faers_top, "a")[["pt", "a", "prr", "prr_lo", "ror", "ror_lo"]]
        sp = stop_drug.loc[key]
        detail = {
            "key": key,
            "slug": slug,
            "names": aliases.get(key, []),
            "epc": _num(sp["epc"]),
            "reviews": int(sp["reviews"]),
            "mean_rating": _num(rating.get(key)),
            "effectiveness": {str(e): _num(v) for e, v in eff.get(key, pd.Series()).items()},
            "stop": {c: _num(sp[c]) for c in stop_cols},
            "top_quit_pts": json.loads(sp["top_quit_pts"]),
            "signals": table,
            "faers_top": _records(f),
        }
        (out_dir / "drugs" / f"{slug}.json").write_text(
            json.dumps(detail, ensure_ascii=False), encoding="utf-8", newline="\n"
        )
        index.append(
            {
                "key": key,
                "slug": slug,
                "names": detail["names"],
                "epc": detail["epc"],
                "reviews": detail["reviews"],
                "review_signals": int(rows["rev_signal_evans"].sum()),
                "shared_signals": int(
                    (rows["rev_signal_evans"] & rows["faers_signal_evans"].fillna(False)).sum()
                ),
                "stopped_rate": _num(sp["stopped_rate"]),
                "ae_stop_rate": _num(sp["ae_stop_rate"]),
            }
        )

    classes = stop_cls.assign(top_quit_pts=stop_cls["top_quit_pts"].map(json.loads))
    by_epc = defaultdict(list)
    for d in index:
        if d["epc"]:
            by_epc[d["epc"]].append(d["slug"])
    classes_out = [
        {
            **{c: _num(v) for c, v in r.items() if c != "top_quit_pts"},
            "top_quit_pts": r["top_quit_pts"],
            "drugs": sorted(by_epc.get(r["epc"], [])),
        }
        for r in classes.to_dict(orient="records")
    ]
    reports = PROJECT_ROOT / "reports"
    meta = {
        "disclaimer": DISCLAIMER,
        "attribution": ATTRIBUTION,
        "signals": json.loads((reports / "signals" / "summary.json").read_text(encoding="utf-8")),
        "stop_profiles": json.loads(
            (reports / "signals" / "stop_profiles.json").read_text(encoding="utf-8")
        ),
        "evaluation": evaluation(reports),
        "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": git_sha(),
    }
    for name, obj in (("index", index), ("classes", classes_out), ("meta", meta)):
        (out_dir / f"{name}.json").write_text(
            json.dumps(obj, ensure_ascii=False), encoding="utf-8", newline="\n"
        )

    size = sum(p.stat().st_size for p in out_dir.rglob("*.json"))
    report = {
        "drugs": len(index),
        "classes": len(classes_out),
        "drug_pt_rows": len(comp),
        "rows_with_quotes": n_rows_quoted,
        "quotes": n_quotes,
        "bundle_mb": round(size / 1e6, 1),
        "meta": {"config": args.config, "git_sha": git_sha(), "built_utc": meta["built_utc"]},
    }
    rp = PROJECT_ROOT / cfg["report"]
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    log.info("bundle: %s", report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
