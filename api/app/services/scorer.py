"""Deterministic 4-component scoring per plan §4.4.

Components: HS Prefix (0-40), Semantic (0-30), Structure (0-20), Heuristic (0-10).
Total clipped to [0, 100].
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.services.embedder import similarity, tokenize

EXPECTED_CODE_LEN = {"CN": 10, "ID": 8}


@dataclass(frozen=True)
class Score:
    hs_prefix: float
    semantic: float
    structure: float
    heuristic: float

    @property
    def total(self) -> float:
        return max(0.0, min(100.0, self.hs_prefix + self.semantic + self.structure + self.heuristic))


def _hs_prefix_score(query_hs6: Optional[str], query_hs4: Optional[str], cand_hs6: str) -> float:
    if query_hs6 and cand_hs6 == query_hs6:
        return 40.0
    if query_hs4 and cand_hs6.startswith(query_hs4):
        return 20.0
    if query_hs6 and cand_hs6[:2] == query_hs6[:2]:
        return 8.0
    if query_hs4 and cand_hs6[:2] == query_hs4[:2]:
        return 8.0
    return 0.0


def _semantic_score(query_text: str, candidate: dict) -> tuple[float, float]:
    """Return (component_score 0-30, raw_cosine 0-1)."""
    cand_text = " ".join(
        filter(None, (candidate.get("description"), candidate.get("description_local")))
    )
    sim = similarity(query_text, cand_text)
    return 30.0 * max(0.0, sim), sim


def _structure_score(
    query_hs6: Optional[str],
    candidate: dict,
) -> float:
    score = 20.0
    cand_hs6 = candidate.get("hs6", "")
    country = candidate.get("country")
    code = candidate.get("code", "")

    # Anchor agreement (only deduct when both sides have an anchor that disagrees)
    if query_hs6 and cand_hs6 and cand_hs6 != query_hs6:
        score -= 10

    # Code length consistent with country convention.
    # Skip the check when the row is HS6-only (code == hs6) — that means the
    # national-extension digits are acknowledged as absent (e.g. WITS exports),
    # not silently wrong. Only penalize rows that *do* attempt a national code
    # but at the wrong length.
    expected = EXPECTED_CODE_LEN.get(country)
    if expected is not None and code != cand_hs6 and len(code) != expected:
        score -= 5

    # Tariff type populated
    if not candidate.get("tariff_type"):
        score -= 3

    return max(0.0, score)


def _heuristic_score(query_text: str, candidate: dict) -> float:
    score = 0.0
    q_tokens = set(tokenize(query_text))
    c_tokens = set(tokenize(candidate.get("description", "")))
    overlap = q_tokens & c_tokens
    if len(overlap) >= 3:
        score += 5
    elif len(overlap) >= 1:
        score += 2
    if candidate.get("hs6") and candidate.get("code", "").startswith(candidate["hs6"]):
        score += 3
    return max(0.0, min(10.0, score))


def score_candidate(
    *,
    query_hs6: Optional[str],
    query_hs4: Optional[str],
    candidate: dict,
    query_text: str,
    query_kind: str,
) -> Score:
    hs_prefix = _hs_prefix_score(query_hs6, query_hs4, candidate.get("hs6", ""))
    semantic, _ = _semantic_score(query_text, candidate)
    structure = _structure_score(query_hs6, candidate)
    heuristic = _heuristic_score(query_text, candidate)
    return Score(
        hs_prefix=hs_prefix,
        semantic=round(semantic, 2),
        structure=structure,
        heuristic=heuristic,
    )


def semantic_pct(query_text: str, candidate: dict) -> float:
    """Raw cosine 0-1 — used by the label classifier and explanation."""
    _, sim = _semantic_score(query_text, candidate)
    return sim
