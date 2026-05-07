"""Lightweight, deterministic, dependency-free term-frequency embedder.

We use a hand-rolled TF cosine similarity over normalized word tokens. This is
a deliberate v1 simplification: it is offline, fast, and reproducible in tests.
A future iteration can swap this for sentence-transformers without changing the
interface.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lowercase, alphanumeric-split, simple plural-stripping stemmer."""
    if not text:
        return []
    raw = _TOKEN_RE.findall(text.lower())
    out: list[str] = []
    for tok in raw:
        # Naive stemming: strip trailing 's' on tokens >=4 chars (smartphones -> smartphone)
        if len(tok) >= 4 and tok.endswith("s") and not tok.endswith("ss"):
            tok = tok[:-1]
        out.append(tok)
    return out


def vectorize(text: str) -> Counter[str]:
    return Counter(tokenize(text))


def cosine(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a) & set(b)
    if not common:
        return 0.0
    dot = sum(a[t] * b[t] for t in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def similarity(query: str, document: str) -> float:
    """Cosine similarity between two raw strings."""
    return cosine(vectorize(query), vectorize(document))


def best_match(query: str, documents: Iterable[str]) -> tuple[int, float]:
    """Return (index, similarity) of the most similar document. (-1, 0.0) if empty."""
    qv = vectorize(query)
    best_idx, best_sim = -1, 0.0
    for i, doc in enumerate(documents):
        s = cosine(qv, vectorize(doc))
        if s > best_sim:
            best_idx, best_sim = i, s
    return best_idx, best_sim
