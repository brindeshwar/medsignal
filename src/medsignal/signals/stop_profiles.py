"""Discontinuation-reason profiles per active ingredient and per drug class.

Usage:
    uv run python -m medsignal.signals.stop_profiles --config configs/signals.yaml

Inputs: review-level student labels (ADR-0022), review -> ingredient (ADR-0025), linked mentions
(ADR-0024). For each ingredient with >= ``faers.min_reviews`` reviews: share of reviews saying the
patient stopped or planned to stop (Wilson 95% CI), the reasons among those, and the PTs most often
mentioned in reviews that stopped because of an adverse event. Classes are the FDA Established
Pharmacologic Class (EPC) from NLM RxClass (FDA SPL source); combination products are grouped as
"<class> + <class>" only if every part has a class. Rankings use the lower 95% bound, and shares
need >= ``stop_profiles.min_stops`` stopped reviews, so small groups do not top the lists.

Caveats: the labels are model predictions validated only against the LLM teacher (no human gold
exists for discontinuation); reviewers are self-selected, so rates describe reviewers, not patients.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from medsignal.signals.drugs import RxNavClient
from medsignal.signals.faers import ingredient_parts
from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)

STOPPED = ("yes", "planned")
Z95 = 1.959964


def wilson(k: np.ndarray | pd.Series, n: np.ndarray | pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Wilson score 95% interval for k successes out of n (n > 0)."""
    k, n = np.asarray(k, dtype=float), np.asarray(n, dtype=float)
    p = k / n
    z2 = Z95**2
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z95 * np.sqrt(p * (1 - p) / n + z2 / (4 * n**2)) / (1 + z2 / n)
    return centre - half, centre + half


def profiles(
    labels: pd.DataFrame,
    group: pd.Series,
    reasons: list[str],
) -> pd.DataFrame:
    """Per group: reviews, stopped (yes/planned) rate with CI, and each reason's share of stops.

    ``labels``: review_id, discontinued, stop_reasons (list). ``group``: review_id -> group key.
    """
    df = labels.assign(group=labels["review_id"].map(group)).dropna(subset=["group"])
    df = df.assign(stopped=df["discontinued"].isin(STOPPED))
    out = df.groupby("group").agg(reviews=("review_id", "size"), stopped=("stopped", "sum"))
    out["stopped_rate"] = out["stopped"] / out["reviews"]
    out["stopped_lo"], out["stopped_hi"] = wilson(out["stopped"], out["reviews"])
    st = df[df["stopped"]].explode("stop_reasons")
    counts = pd.crosstab(st["group"], st["stop_reasons"]).reindex(
        index=out.index, columns=reasons, fill_value=0
    )
    denom = out["stopped"].where(out["stopped"] > 0)
    for r in reasons:
        out[f"n_{r}"] = counts[r]
        out[f"share_{r}"] = counts[r] / denom
    ae = counts.get("adverse_event", 0)
    out["ae_stop_rate"] = ae / out["reviews"]
    out["ae_stop_lo"], out["ae_stop_hi"] = wilson(ae, out["reviews"])
    return out.reset_index().rename(columns={"group": "key"})


def top_quit_pts(
    labels: pd.DataFrame, mentions: pd.DataFrame, group: pd.Series, k: int
) -> dict[str, list[tuple[str, int]]]:
    """Per group: PTs most often mentioned in reviews that stopped because of an adverse event."""
    ae = labels[
        labels["discontinued"].isin(STOPPED)
        & labels["stop_reasons"].map(lambda r: "adverse_event" in list(r))
    ]["review_id"]
    m = mentions[mentions["review_id"].isin(ae) & ~mentions["generic"]].dropna(subset=["pt"])
    m = m.drop_duplicates(["review_id", "pt"]).assign(group=lambda x: x["review_id"].map(group))
    counts = m.dropna(subset=["group"]).groupby(["group", "pt"]).size()
    return {
        str(g): [(str(pt), int(n)) for (_, pt), n in s.nlargest(k).items()]
        for g, s in counts.groupby(level=0)
    }


def epc_classes(rx: RxNavClient, name: str) -> list[str]:
    """FDA Established Pharmacologic Classes of one ingredient (RxClass, FDASPL source)."""
    res = rx.get(
        "/rxclass/class/byDrugName.json",
        {"drugName": name, "relaSource": "FDASPL", "relas": "has_epc"},
    )
    items = res.get("rxclassDrugInfoList", {}).get("rxclassDrugInfo", [])
    return sorted({i["rxclassMinConceptItem"]["className"] for i in items})


def ingredient_class(rx: RxNavClient, key: str) -> str | None:
    """One class label per ingredient set: the first EPC of each part, joined by " + "."""
    parts = []
    for part in ingredient_parts(key):
        classes = epc_classes(rx, part.lower())
        if not classes:
            return None
        parts.append(classes[0])
    return " + ".join(sorted(set(parts)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/signals.yaml")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env()
    cfg = load_config(args.config)
    sp = cfg["stop_profiles"]
    norm_cfg = load_config(cfg["normalization_config"])
    sd = PROJECT_ROOT / cfg["faers"]["out_dir"]

    labels = pd.read_parquet(
        PROJECT_ROOT / sp["labels"], columns=["review_id", "discontinued", "stop_reasons"]
    )
    ri = pd.read_parquet(sd / "review_ingredients.parquet").dropna()
    counts = ri["ingredient_key"].value_counts()
    keep = counts[counts >= int(cfg["faers"]["min_reviews"])].index
    ing = ri[ri["ingredient_key"].isin(keep)].set_index("review_id")["ingredient_key"]
    reasons = list(sp["reasons"])

    rx = RxNavClient(PROJECT_ROOT / cfg["drugs"]["cache_dir"])
    epc = {key: c for key in keep if (c := ingredient_class(rx, key))}
    cls = ing.map(epc).dropna()

    mentions = pd.read_parquet(
        PROJECT_ROOT / norm_cfg["corpus"]["out"], columns=["review_id", "pt", "generic"]
    )
    k = int(sp["top_pts"])
    by_drug = profiles(labels, ing, reasons).rename(columns={"key": "ingredient"})
    by_drug["epc"] = by_drug["ingredient"].map(epc)
    quit_drug = top_quit_pts(labels, mentions, ing, k)
    by_drug["top_quit_pts"] = by_drug["ingredient"].map(lambda i: json.dumps(quit_drug.get(i, [])))

    n_ing = pd.Series(epc).value_counts()
    cls_keep = n_ing[n_ing >= int(sp["min_class_ingredients"])].index
    cls = cls[cls.isin(cls_keep)]
    by_class = profiles(labels, cls, reasons).rename(columns={"key": "epc"})
    by_class["ingredients"] = by_class["epc"].map(n_ing)
    quit_cls = top_quit_pts(labels, mentions, cls, k)
    by_class["top_quit_pts"] = by_class["epc"].map(lambda c: json.dumps(quit_cls.get(c, [])))

    by_drug.to_parquet(sd / "stop_profiles_drug.parquet", index=False)
    by_class.to_parquet(sd / "stop_profiles_class.parquet", index=False)

    min_stops = int(sp["min_stops"])

    def rows(df: pd.DataFrame, name: str, sort: str, n: int) -> list[dict[str, Any]]:
        cols = [name, "reviews", "stopped", "stopped_rate", "stopped_lo", "stopped_hi"]
        cols += ["ae_stop_rate", "ae_stop_lo", "ae_stop_hi"]
        cols += [f"share_{r}" for r in ("adverse_event", "lack_of_efficacy", "cost_access")]
        d = df[df["stopped"] >= min_stops] if sort.startswith("share_") else df
        out: list[dict[str, Any]] = json.loads(
            d.sort_values(sort, ascending=False)[[*cols, "top_quit_pts"]]
            .head(n)
            .round(4)
            .to_json(orient="records")
        )
        for r in out:
            r["top_quit_pts"] = json.loads(r["top_quit_pts"])
        return out

    n_top = int(sp["report_top"])
    overall = labels[labels["review_id"].isin(ing.index)]
    stopped = overall[overall["discontinued"].isin(STOPPED)]
    report = {
        "ingredients": len(by_drug),
        "ingredients_with_epc": len(epc),
        "classes_reported": len(by_class),
        "reviews": len(overall),
        "stopped_or_planned": len(stopped),
        "reason_shares_of_stops": (stopped["stop_reasons"].explode().value_counts() / len(stopped))
        .round(4)
        .to_dict(),
        "top_drugs_by_ae_stop_rate_lower_bound": rows(by_drug, "ingredient", "ae_stop_lo", n_top),
        "top_classes_by_ae_stop_rate_lower_bound": rows(by_class, "epc", "ae_stop_lo", n_top),
        "top_classes_by_lack_of_efficacy_share_min_stops": rows(
            by_class, "epc", "share_lack_of_efficacy", n_top
        ),
        "caveat": "Student-model labels validated only against the LLM teacher; reviewers are "
        "self-selected. Rates describe reviewers, not patients.",
        "meta": {
            "config": args.config,
            "git_sha": git_sha(),
            "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        },
    }
    (PROJECT_ROOT / sp["report"]).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    log.info(
        "profiles: %s ingredients, %s classes; %s of %s reviews stopped/planned",
        len(by_drug),
        len(by_class),
        len(stopped),
        len(overall),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
