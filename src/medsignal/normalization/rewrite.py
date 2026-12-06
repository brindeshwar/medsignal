"""LLM query rewriting for low-confidence mentions: patient wording -> standard medical term.

SapBERT handles synonyms but not misspellings or loose lay wording ("diarhea", "crabbiness"). For
mentions whose best SapBERT score is below a dev-tuned threshold, the local LLM rewrites the mention
into a standard term, and the rewritten term is linked again (exact name, else SapBERT). The LLM
never sees the candidate list, so it cannot pick a rare look-alike term; it only normalises wording.
Answers are cached per mention string (JSONL), so runs are resumable and repeatable (ADR-0024).
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from pydantic import BaseModel, Field

log = logging.getLogger(__name__)

SYSTEM = (
    "You normalise how patients describe a drug side effect into the standard medical term, "
    "as used for MedDRA Preferred Terms in FDA adverse event reports (British spelling, e.g. "
    "'Diarrhoea', 'Oedema'). Correct misspellings. Keep the body site when the patient gives one "
    "(e.g. 'Pain in extremity', 'Neck pain'). Drop intensity words (very, terrible, extreme). "
    "Return one term. If the text is not a symptom or medical event, return 'unclear'."
)

# Invented examples (not taken from CADEC, which is used for evaluation).
EXAMPLES: list[tuple[str, str]] = [
    ("couldnt stop throwing up", "Vomiting"),
    ("my ankles puffed up", "Peripheral swelling"),
    ("felt like the room was spinning", "Vertigo"),
    ("zero sex drive", "Libido decreased"),
    ("really bad itchy skin", "Pruritus"),
    ("hart racing", "Palpitations"),
    ("the price", "unclear"),
]


class Rewrite(BaseModel):
    term: str = Field(min_length=1, max_length=80)


def build_messages(mention: str) -> list[dict[str, str]]:
    msgs = [{"role": "system", "content": SYSTEM}]
    for src, tgt in EXAMPLES:
        msgs.append({"role": "user", "content": src})
        msgs.append({"role": "assistant", "content": json.dumps({"term": tgt})})
    msgs.append({"role": "user", "content": mention})
    return msgs


@dataclass
class TermRewriter:
    model: str
    cache_path: Path
    host: str = field(
        default_factory=lambda: os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    )
    seed: int = 7
    timeout_s: float = 300.0
    # Ollama answers 500 while a model is (re)loading or GPU memory is contended; retry with waits.
    backoff_s: tuple[float, ...] = (5.0, 30.0, 120.0)
    _cache: dict[str, str] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        if self.cache_path.exists():
            for line in self.cache_path.read_text(encoding="utf-8").splitlines():
                rec = json.loads(line)
                if rec["model"] == self.model:
                    self._cache[rec["mention"]] = rec["term"]

    def rewrite_one(self, client: httpx.Client, mention: str) -> str:
        payload = {
            "model": self.model,
            "messages": build_messages(mention),
            "format": Rewrite.model_json_schema(),
            "stream": False,
            "think": False,
            "options": {"temperature": 0.0, "seed": self.seed, "num_ctx": 2048},
        }
        for wait in (*self.backoff_s, None):
            try:
                resp = client.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout_s)
                resp.raise_for_status()
                return Rewrite.model_validate_json(resp.json()["message"]["content"]).term.strip()
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if wait is None:
                    raise
                log.warning("Ollama error (%s); retrying in %.0f s", exc, wait)
                time.sleep(wait)
        raise AssertionError("unreachable")

    def rewrite(self, mentions: list[str]) -> dict[str, str]:
        """Rewritten term per mention (cached; new answers appended to the cache file)."""
        todo = sorted({m for m in mentions if m not in self._cache})
        if todo:
            log.info("rewriting %s new mention strings with %s", len(todo), self.model)
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            with httpx.Client() as client, self.cache_path.open("a", encoding="utf-8") as f:
                for i, m in enumerate(todo, 1):
                    term = self.rewrite_one(client, m)
                    self._cache[m] = term
                    f.write(json.dumps({"mention": m, "term": term, "model": self.model}) + "\n")
                    f.flush()
                    if i % 200 == 0:
                        log.info("%s/%s", i, len(todo))
        return {m: self._cache[m] for m in mentions}
