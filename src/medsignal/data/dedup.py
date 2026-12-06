"""Within-source de-duplication and cross-source (UCI <-> DrugRev) matching.

Why these keys (measured 2026-10-13, see docs/DATA.md and ADR-0011):
- Drugs.com lists one review under several drug names (brand/generic), so duplicates share text *and* date.
- DrugRev truncates many reviews, so cross-source matching uses a text prefix. Prefix alone gives false
  matches (13% rating disagreement at 40 chars); prefix + date + rating gives 100% rating agreement.
- Keys use letters and digits only (``match_key``): DrugRev drops some punctuation, and keys that kept
  it missed ~13K cross-source duplicates (ADR-0023). ``review_id`` still hashes the whitespace-only
  normalisation so IDs of unaffected reviews do not change.
"""

from __future__ import annotations

import hashlib

import pandas as pd

from medsignal.data.clean import match_key, normalize_for_matching


def _unique_sorted(values: pd.Series) -> list[str]:
    return sorted({v for v in values if isinstance(v, str) and v})


def review_id(date: pd.Timestamp, norm_text: str) -> str:
    """Stable ID from date + normalised text (survives re-runs and row reordering)."""
    key = f"{date:%Y-%m-%d}|{norm_text}".encode()
    return hashlib.sha1(key, usedforsecurity=False).hexdigest()[:16]


def dedup_within(df: pd.DataFrame) -> pd.DataFrame:
    """Collapse rows with the same (match key, date) into one review.

    Keeps every drug name / condition the review was listed under (``drug_aliases``,
    ``conditions``), the modal rating, the max helpful count, and ``n_listings``.
    """
    work = df.assign(key=df["text"].map(match_key))
    grouped = work.groupby(["key", "date"], sort=False)
    out = grouped.agg(
        source=("source", "first"),
        text=("text", "first"),
        rating=("rating", lambda s: int(s.mode().iloc[0])),
        rating_conflict=("rating", lambda s: bool((s != s.iloc[0]).any())),
        helpful_count=("helpful_count", "max"),
        duration=("duration", "first"),
        drug_aliases=("drug", _unique_sorted),
        conditions=("condition", _unique_sorted),
        n_listings=("text", "size"),
    ).reset_index()
    out["norm"] = out["text"].map(normalize_for_matching)
    out["drug"] = out["drug_aliases"].map(lambda a: a[0] if a else None)
    out["condition"] = out["conditions"].map(lambda c: c[0] if c else None)
    return out


def match_cross_source(
    uci: pd.DataFrame, drugrev: pd.DataFrame, prefix_chars: int = 40, min_short_chars: int = 15
) -> pd.DataFrame:
    """Return pairs (uci_idx, drugrev_idx) of the same review in both de-duplicated sources.

    Each DrugRev review matches at most one UCI review; a UCI review may absorb several DrugRev
    reviews (the same review scraped with different truncation).

    Pass 1: same date + rating + first ``prefix_chars`` normalised characters.
    Pass 2: DrugRev texts shorter than ``prefix_chars`` (but >= ``min_short_chars``) that are a
    prefix of a UCI text with the same date + rating.
    """
    u = uci[["key", "date", "rating"]].assign(uci_idx=uci.index)
    d = drugrev[["key", "date", "rating"]].assign(drugrev_idx=drugrev.index)
    u["p"] = u["key"].str[:prefix_chars]
    d["p"] = d["key"].str[:prefix_chars]

    long_d = d[d["key"].str.len() >= prefix_chars]
    pass1 = long_d.merge(u, on=["p", "date", "rating"])[["uci_idx", "drugrev_idx"]]

    short_d = d[(d["key"].str.len() < prefix_chars) & (d["key"].str.len() >= min_short_chars)]
    cand = short_d.merge(u, on=["date", "rating"], suffixes=("_d", "_u"))
    hit = [ut.startswith(dt) for ut, dt in zip(cand["key_u"], cand["key_d"], strict=True)]
    pass2 = cand.loc[hit, ["uci_idx", "drugrev_idx"]]

    pairs = pd.concat([pass1, pass2], ignore_index=True)
    # A DrugRev review that matches several UCI reviews is assigned to the first one.
    pairs = pairs.drop_duplicates("drugrev_idx")
    return pairs.reset_index(drop=True)


def ends_without_terminal_punctuation(text: str) -> bool:
    """Candidate truncation signal (text does not end in . ! ? ) or a quote).

    Evaluated on matched pairs in build_report.json; too weak to use as a row-level flag.
    """
    return not text.rstrip().endswith((".", "!", "?", ")", '"', "'"))


def merge_sources(uci: pd.DataFrame, drugrev: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Merge de-duplicated UCI and DrugRev reviews.

    Matched reviews keep the UCI text (full length) and gain DrugRev's duration and aliases.
    Returns (merged reviews, one-to-one matched pairs with length ratio for reporting). Extra
    DrugRev copies of an already matched UCI review are dropped too; their aliases are kept.
    """
    all_pairs = match_cross_source(uci, drugrev)
    pairs = all_pairs.drop_duplicates("uci_idx").reset_index(drop=True)
    uci = uci.copy()
    drugrev = drugrev.copy()

    u_rows = uci.loc[pairs["uci_idx"]].reset_index(drop=True)
    d_rows = drugrev.loc[pairs["drugrev_idx"]].reset_index(drop=True)
    pairs = pairs.assign(
        length_ratio=d_rows["text"].str.len().to_numpy() / u_rows["text"].str.len().to_numpy(),
        drugrev_no_terminal_punct=d_rows["text"].map(ends_without_terminal_punctuation).to_numpy(),
    )

    uci["possibly_truncated"] = False
    uci.loc[pairs["uci_idx"], "source"] = "both"
    uci.loc[pairs["uci_idx"], "duration"] = d_rows["duration"].to_numpy()
    uci.loc[pairs["uci_idx"], "helpful_count"] = (
        pd.concat([u_rows["helpful_count"], d_rows["helpful_count"]], axis=1).max(axis=1).to_numpy()
    )
    uci.loc[pairs["uci_idx"], "drug_aliases"] = pd.Series(
        [
            sorted(set(a) | set(b))
            for a, b in zip(u_rows["drug_aliases"], d_rows["drug_aliases"], strict=True)
        ],
        index=pairs["uci_idx"].to_numpy(),
        dtype=object,
    )

    # DrugRev cuts reviews at sentence boundaries, so truncation is not detectable per row
    # (the punctuation heuristic is reported in build_report.json for evidence). Every
    # DrugRev-only review is therefore flagged as possibly truncated.
    extra = all_pairs.loc[~all_pairs["drugrev_idx"].isin(pairs["drugrev_idx"])]
    extra_aliases: dict[int, set[str]] = {}
    for u_idx, d_aliases in zip(
        extra["uci_idx"], drugrev.loc[extra["drugrev_idx"], "drug_aliases"], strict=True
    ):
        extra_aliases.setdefault(u_idx, set()).update(d_aliases)
    if extra_aliases:
        idx = list(extra_aliases)
        uci.loc[idx, "drug_aliases"] = pd.Series(
            [sorted(set(uci.loc[i, "drug_aliases"]) | extra_aliases[i]) for i in idx],
            index=idx,
            dtype=object,
        )
    rest = drugrev.drop(index=all_pairs["drugrev_idx"]).assign(possibly_truncated=True)

    merged = pd.concat([uci, rest], ignore_index=True)
    merged["review_id"] = [
        review_id(dt, n) for dt, n in zip(merged["date"], merged["norm"], strict=True)
    ]
    return merged, pairs
