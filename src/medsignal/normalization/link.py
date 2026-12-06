"""Mention -> MedDRA PT candidates: exact name match first, then SapBERT nearest neighbours.

SapBERT (Liu et al. 2021) is a biomedical encoder trained so that synonyms of one UMLS concept
embed close together; the [CLS] vector of a short surface form is its representation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np

_WS = re.compile(r"\s+")


def norm_mention(text: str) -> str:
    """Lower-case, whitespace-collapsed surface form (the unit that gets embedded and cached)."""
    return _WS.sub(" ", text).strip().lower()


@dataclass
class SapBertEncoder:
    """Batched [CLS] embeddings, L2-normalised."""

    model_name: str
    device: str = "cpu"
    batch_size: int = 256
    max_length: int = 25
    _tok: Any = field(default=None, init=False, repr=False)
    _model: Any = field(default=None, init=False, repr=False)

    def _load(self) -> None:
        from transformers import AutoModel, AutoTokenizer

        self._tok = AutoTokenizer.from_pretrained(self.model_name)
        self._model = AutoModel.from_pretrained(self.model_name).to(self.device).eval()

    def encode(self, texts: list[str]) -> np.ndarray:
        import torch

        if self._model is None:
            self._load()
        out = []
        with torch.no_grad():
            for i in range(0, len(texts), self.batch_size):
                enc = self._tok(
                    texts[i : i + self.batch_size],
                    padding=True,
                    truncation=True,
                    max_length=self.max_length,
                    return_tensors="pt",
                ).to(self.device)
                cls = self._model(**enc).last_hidden_state[:, 0].float()
                out.append(torch.nn.functional.normalize(cls, dim=-1).cpu().numpy())
        return np.concatenate(out) if out else np.zeros((0, 0), dtype=np.float32)


def frequency_prior(n_lists: np.ndarray) -> np.ndarray:
    """In [0, 1]: log share of FAERS top lists (global + per class) that contain the term."""
    n = np.asarray(n_lists, dtype=float)
    out: np.ndarray = np.log1p(n) / np.log1p(n.max())
    return out


class Linker:
    """Rank vocabulary terms for each mention.

    score = cosine + ``prior_weight`` x frequency prior. Without the prior, rare FAERS terms that
    are lexically close win over the common concept a patient means ("gas" -> INTRAVASCULAR GAS
    instead of FLATULENCE). The weight is tuned on CADEC dev (ADR-0024).
    """

    def __init__(
        self,
        terms: list[str],
        term_vectors: np.ndarray,
        prior: np.ndarray | None = None,
        prior_weight: float = 0.0,
    ) -> None:
        self.terms = terms
        self.vectors = term_vectors
        self.prior = np.zeros(len(terms)) if prior is None else np.asarray(prior, dtype=float)
        self.prior_weight = prior_weight
        self._exact = {norm_mention(t): i for i, t in enumerate(terms)}

    def is_exact(self, mention: str) -> bool:
        return norm_mention(mention) in self._exact

    def rank(
        self, mentions: list[str], mention_vectors: np.ndarray, k: int = 5
    ) -> list[list[tuple[str, float]]]:
        """Top-``k`` (term, score) per mention; an exact name match is placed first (score 1.0)."""
        sims = mention_vectors @ self.vectors.T + self.prior_weight * self.prior
        top = np.argsort(-sims, axis=1)[:, :k]
        out: list[list[tuple[str, float]]] = []
        for m, row, idx in zip(mentions, sims, top, strict=True):
            cands = [(self.terms[j], float(row[j])) for j in idx]
            exact = self._exact.get(norm_mention(m))
            if exact is not None:
                cands = [(self.terms[exact], 1.0)] + [c for c in cands if c[0] != self.terms[exact]]
                cands = cands[:k]
            out.append(cands)
        return out
