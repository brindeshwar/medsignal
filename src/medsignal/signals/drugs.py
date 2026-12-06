"""Resolve review drug names to active ingredients with NLM RxNav (RxNorm), for per-drug signals.

Usage:
    uv run python -m medsignal.signals.drugs --config configs/signals.yaml

Why not the drug groups used for splits: those are built from names that co-occur on a review, and
co-listing chains unrelated drugs (Zoloft and Ativan end up in one group). That is harmless, even
conservative, for leakage-free splits, but wrong for "which drug is this review about".
RxNorm maps brands and generics to ingredients ("Ambien" -> zolpidem). Combination products map to
their multi-ingredient concept ("Ethinyl estradiol / norgestimate"). Free public API, no key; only
drug names are sent. Responses are cached on disk (ADR-0025).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

from medsignal.utils import PROJECT_ROOT, git_sha, load_config, load_env

log = logging.getLogger(__name__)


@dataclass
class RxNavClient:
    cache_dir: Path
    base_url: str = "https://rxnav.nlm.nih.gov/REST"
    min_interval_s: float = 0.06  # NLM asks for at most 20 requests/second
    transport: httpx.BaseTransport | None = None
    live_calls: int = field(default=0, init=False)
    _last: float = field(default=0.0, init=False, repr=False)

    def __post_init__(self) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._http = httpx.Client(base_url=self.base_url, timeout=30.0, transport=self.transport)

    def get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        key = hashlib.sha1(
            json.dumps({"path": path, **params}, sort_keys=True).encode(), usedforsecurity=False
        ).hexdigest()
        file = self.cache_dir / f"{key}.json"
        if file.exists():
            cached: dict[str, Any] = json.loads(file.read_text(encoding="utf-8"))
            return cached
        for wait in (2.0, 10.0, None):
            gap = self.min_interval_s - (time.monotonic() - self._last)
            if gap > 0:
                time.sleep(gap)
            self._last = time.monotonic()
            self.live_calls += 1
            try:
                resp = self._http.get(path, params=params)
                resp.raise_for_status()
                data: dict[str, Any] = resp.json()
                break
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                if wait is None:
                    raise
                log.warning("RxNav error %s; retrying in %.0fs", e, wait)
                time.sleep(wait)
        file.write_text(
            json.dumps({"path": path, "params": params, **data}) + "\n", encoding="utf-8"
        )
        return data

    def rxcui(self, name: str) -> str | None:
        """RxNorm concept for a drug name (normalised string match), or None."""
        ids = self.get("/rxcui.json", {"name": name, "search": 2}).get("idGroup", {})
        found = ids.get("rxnormId") or []
        return str(found[0]) if found else None

    def ingredients(self, rxcui: str) -> tuple[list[str], str | None]:
        """(single ingredients, multi-ingredient name or None) related to a concept."""
        groups = (
            self.get(f"/rxcui/{rxcui}/related.json", {"tty": "IN MIN"})
            .get("relatedGroup", {})
            .get("conceptGroup", [])
        )
        names: dict[str, list[str]] = {"IN": [], "MIN": []}
        for g in groups:
            for c in g.get("conceptProperties") or []:
                names[g["tty"]].append(c["name"])
        mins = sorted(set(names["MIN"]))
        return sorted(set(names["IN"])), (mins[0] if len(mins) == 1 else None)


def ingredient_key(ins: list[str], min_name: str | None) -> str | None:
    """One key per active-ingredient set: the MIN name for combinations, else the IN names."""
    if min_name:
        return min_name.lower()
    return " / ".join(sorted(i.lower() for i in ins)) or None


def resolve_names(client: RxNavClient, names: list[str]) -> pd.DataFrame:
    rows = []
    for i, name in enumerate(names, 1):
        cui = client.rxcui(name)
        ins, mn = client.ingredients(cui) if cui else ([], None)
        rows.append(
            {
                "name": name,
                "rxcui": cui,
                "ingredients": ins,
                "ingredient_key": ingredient_key(ins, mn),
            }
        )
        if i % 500 == 0:
            log.info("%s/%s names", i, len(names))
    return pd.DataFrame(rows)


def review_ingredient(aliases: list[str], key_by_name: dict[str, str | None]) -> str | None:
    """The review's ingredient key if its resolved aliases agree on exactly one, else None."""
    keys = {key_by_name.get(a) for a in aliases} - {None}
    return next(iter(keys)) if len(keys) == 1 else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/signals.yaml")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env()
    cfg = load_config(args.config)
    d = cfg["drugs"]
    data_cfg = load_config(cfg["data_config"])
    reviews = pd.read_parquet(
        PROJECT_ROOT / data_cfg["paths"]["interim"] / "reviews.parquet",
        columns=["review_id", "drug_aliases"],
    )
    names = sorted({n for a in reviews["drug_aliases"] for n in a})
    client = RxNavClient(PROJECT_ROOT / d["cache_dir"])
    table = resolve_names(client, names)
    key_by_name = dict(zip(table["name"], table["ingredient_key"], strict=True))
    reviews["ingredient_key"] = [review_ingredient(a, key_by_name) for a in reviews["drug_aliases"]]
    n_keys = Counter(len({key_by_name.get(x) for x in a} - {None}) for a in reviews["drug_aliases"])

    out = PROJECT_ROOT / d["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out, index=False)
    reviews[["review_id", "ingredient_key"]].to_parquet(
        out.with_name("review_ingredients.parquet"), index=False
    )
    report = {
        "names": len(names),
        "names_resolved": int(table["ingredient_key"].notna().sum()),
        "ingredient_keys": int(table["ingredient_key"].nunique()),
        "reviews": len(reviews),
        "reviews_resolved": int(reviews["ingredient_key"].notna().sum()),
        "reviews_by_number_of_distinct_keys": {str(k): v for k, v in sorted(n_keys.items())},
        "live_rxnav_calls": client.live_calls,
        "meta": {
            "config": args.config,
            "git_sha": git_sha(),
            "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        },
    }
    rp = PROJECT_ROOT / d["report"]
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    log.info("resolved %s/%s names", report["names_resolved"], report["names"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
