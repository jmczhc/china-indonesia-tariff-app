"""Template-based explanation generator.

v1 deliberately avoids LLM calls for determinism, offline use, and no API key
dependency. The interface is stable; a future revision can swap the body for
an LLM call without breaking callers.
"""
from __future__ import annotations

from typing import Optional

from app.services.scorer import Score


CAVEAT = (
    "Decision support only — not a binding customs classification. The "
    "displayed rate is the 2022 MFN rate as reported to the World Bank WITS "
    "database at HS6 granularity; national-extension digits and post-2022 "
    "rate changes are not reflected. Confirm with customs.gov.cn / insw.go.id."
)


def _basis(score: Score) -> list[str]:
    bases = []
    if score.hs_prefix >= 40:
        bases.append("hs6_match")
    elif score.hs_prefix >= 20:
        bases.append("hs4_match")
    elif score.hs_prefix > 0:
        bases.append("hs2_match")
    if score.semantic >= 18:
        bases.append("semantic_strong")
    elif score.semantic >= 9:
        bases.append("semantic_moderate")
    if score.structure >= 18:
        bases.append("structure_consistent")
    if score.heuristic >= 5:
        bases.append("heuristic_supportive")
    return bases or ["weak_signal"]


def _divergence(query_hs6: Optional[str], cand_hs6: str) -> Optional[str]:
    if not query_hs6 or not cand_hs6:
        return None
    if query_hs6 == cand_hs6:
        return None
    if query_hs6[:4] == cand_hs6[:4]:
        return (
            f"Divergence at HS6 level: query anchor {query_hs6} vs candidate "
            f"{cand_hs6}. Both share heading {query_hs6[:4]} but the subheading "
            "differs — likely a country-specific extension or reclassification."
        )
    if query_hs6[:2] == cand_hs6[:2]:
        return (
            f"Divergence at HS4 level: query anchor {query_hs6} vs candidate "
            f"{cand_hs6}. Same chapter ({query_hs6[:2]}) but different heading."
        )
    return (
        f"Major divergence: query anchor {query_hs6} vs candidate {cand_hs6}. "
        "Different chapters — review carefully."
    )


def explain(
    *,
    query_text: str,
    query_hs6: Optional[str],
    candidate: dict,
    score: Score,
    label: str,
    semantic_pct: float,
) -> dict:
    cand_hs6 = candidate.get("hs6", "")
    bases = _basis(score)
    divergence = _divergence(query_hs6, cand_hs6)

    parts = []
    if "hs6_match" in bases:
        parts.append(f"HS6 anchor {cand_hs6} matches the query.")
    elif "hs4_match" in bases:
        parts.append(f"HS4 prefix {cand_hs6[:4]} matches; subheading differs.")
    elif "hs2_match" in bases:
        parts.append(f"Same chapter ({cand_hs6[:2]}) but heading differs.")
    else:
        parts.append("No HS prefix overlap.")

    if "semantic_strong" in bases:
        parts.append(f"Description overlap is strong (cosine={semantic_pct:.2f}).")
    elif "semantic_moderate" in bases:
        parts.append(f"Description overlap is moderate (cosine={semantic_pct:.2f}).")
    else:
        parts.append("Description overlap is weak.")

    if "structure_consistent" in bases:
        parts.append("Code structure is consistent with country convention.")

    summary = " ".join(parts) + f" Total confidence: {score.total:.0f}/100 → {label}."

    return {
        "summary": summary,
        "basis": bases,
        "divergence": divergence,
        "caveat": CAVEAT,
    }
