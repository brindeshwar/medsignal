"""Small, cached client for the openFDA drug endpoints (FAERS events, drug labels).

Every response is cached on disk (one JSON file per request, keyed by a hash of the URL parameters),
so analyses are reproducible offline and each query is paid for once. Works without an API key
(1,000 requests/day per IP); ``OPENFDA_API_KEY`` raises the limit and is never written to the cache.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)


class OpenFDAError(RuntimeError):
    """openFDA kept failing (rate limit, server error) after all retries."""


@dataclass
class OpenFDAClient:
    """GET with an on-disk cache, a minimum interval between live calls, and retries."""

    cache_dir: Path
    base_url: str = "https://api.fda.gov"
    min_interval_s: float = 0.3
    backoff_s: tuple[float, ...] = (2.0, 10.0, 60.0)
    api_key: str | None = None
    transport: httpx.BaseTransport | None = None
    _last_call: float = field(default=0.0, init=False, repr=False)
    live_calls: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        if self.api_key is None:
            self.api_key = os.environ.get("OPENFDA_API_KEY", "").strip() or None
        self._http = httpx.Client(base_url=self.base_url, timeout=60.0, transport=self.transport)

    @staticmethod
    def cache_key(endpoint: str, params: dict[str, Any]) -> str:
        blob = json.dumps({"endpoint": endpoint, **params}, sort_keys=True)
        return hashlib.sha1(blob.encode(), usedforsecurity=False).hexdigest()

    def get(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        """JSON for ``endpoint`` (e.g. ``/drug/event.json``); "no matches" (404) -> empty results."""
        path = self.cache_dir / f"{self.cache_key(endpoint, params)}.json"
        if path.exists():
            cached: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            return cached
        query = dict(params)
        if self.api_key:
            query["api_key"] = self.api_key
        for attempt in range(len(self.backoff_s) + 1):
            wait = self.min_interval_s - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            self.live_calls += 1
            try:
                resp = self._http.get(endpoint, params=query)
            except httpx.TransportError as e:
                status, detail = 0, str(e)
            else:
                status, detail = resp.status_code, resp.text[:200]
                if status == 200:
                    data: dict[str, Any] = resp.json()
                    break
                if status == 404:  # openFDA's "No matches found"
                    data = {"meta": {"results": {"total": 0}}, "results": []}
                    break
                if status not in (429, 500, 502, 503, 504):
                    raise OpenFDAError(f"{endpoint} {params}: HTTP {status} {detail}")
            if attempt == len(self.backoff_s):
                raise OpenFDAError(f"{endpoint} {params}: HTTP {status} {detail}")
            log.warning("openFDA HTTP %s, retrying in %.0fs", status, self.backoff_s[attempt])
            time.sleep(self.backoff_s[attempt])
        record = {"endpoint": endpoint, "params": params, **data}
        path.write_text(json.dumps(record) + "\n", encoding="utf-8", newline="\n")
        return record

    def count(
        self, endpoint: str, field_name: str, search: str | None = None, limit: int = 1000
    ) -> list[tuple[str, int]]:
        """Top ``limit`` values of ``field_name`` with report counts.

        openFDA caps count queries at 1000, and (verified 2026-12-06) rejects ``limit=1000`` without
        an API key while accepting 999, so the limit is capped at 999 when no key is set.
        """
        limit = min(limit, 1000 if self.api_key else 999)
        params: dict[str, Any] = {"count": field_name, "limit": limit}
        if search:
            params["search"] = search
        return [(r["term"], int(r["count"])) for r in self.get(endpoint, params).get("results", [])]

    def total(self, endpoint: str, search: str | None = None) -> int:
        """Number of records matching ``search`` (all records if None)."""
        params: dict[str, Any] = {"limit": 1}
        if search:
            params["search"] = search
        return int(self.get(endpoint, params)["meta"]["results"]["total"])


def quote(term: str, upper: bool = True) -> str:
    """openFDA exact-match phrase, quotes removed.

    ``.exact`` fields are case-sensitive: drug and reaction names are upper-case in FAERS, but
    pharmacologic classes are not (e.g. "Serotonin Reuptake Inhibitor [EPC]"), so pass
    ``upper=False`` for those.
    """
    # A backslash inside a quoted phrase is an escape character: FAERS combination values such as
    # "SACUBITRIL\VALSARTAN" match nothing unless it is doubled.
    t = term.replace('"', "").replace("\\", "\\\\")
    return '"' + (t.upper() if upper else t) + '"'


def drug_search(names: list[str]) -> str:
    """FAERS reports listing any of ``names`` as brand, generic or substance name."""
    fields = (
        "patient.drug.openfda.brand_name.exact",
        "patient.drug.openfda.generic_name.exact",
        "patient.drug.openfda.substance_name.exact",
    )
    terms = sorted({quote(n) for n in names if n.strip()})
    return "(" + " OR ".join(f"{f}:{t}" for f in fields for t in terms) + ")"
