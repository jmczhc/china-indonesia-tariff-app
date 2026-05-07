"""HS anchor resolution.

Maps any ParsedQuery to a 6-digit HS anchor (or None if undetermined).

Resolution rules (per plan §4.3):
- cn10 / id8: hs6 = first six digits.
- hs6: identity.
- hs4: no hs6 anchor; hs4 retained for prefix scoring.
- description: choose the corpus row with highest cosine similarity above
  threshold; otherwise None.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal, Optional

from app.services.embedder import similarity
from app.services.parser import ParsedQuery

ANCHOR_THRESHOLD = 0.30  # below this, do not commit to an anchor


@dataclass(frozen=True)
class AnchorResolution:
    hs6: Optional[str]
    hs4: Optional[str]
    method: Literal["code_prefix", "semantic", "none"]
    confidence: float


def resolve_anchor(
    parsed: ParsedQuery,
    corpus: Optional[Iterable[dict]] = None,
) -> AnchorResolution:
    if parsed.kind in ("cn10", "id8"):
        hs6 = parsed.value[:6]
        return AnchorResolution(hs6=hs6, hs4=hs6[:4], method="code_prefix", confidence=1.0)

    if parsed.kind == "hs6":
        return AnchorResolution(
            hs6=parsed.value, hs4=parsed.value[:4], method="code_prefix", confidence=1.0
        )

    if parsed.kind == "hs4":
        return AnchorResolution(
            hs6=None, hs4=parsed.value, method="code_prefix", confidence=1.0
        )

    # Description path
    if not corpus:
        return AnchorResolution(hs6=None, hs4=None, method="none", confidence=0.0)

    best_hs6: Optional[str] = None
    best_sim = 0.0
    for row in corpus:
        text = " ".join(
            filter(
                None,
                (row.get("description"), row.get("description_local")),
            )
        )
        s = similarity(parsed.value, text)
        if s > best_sim:
            best_sim = s
            best_hs6 = row.get("hs6")

    if best_sim < ANCHOR_THRESHOLD or not best_hs6:
        return AnchorResolution(hs6=None, hs4=None, method="none", confidence=best_sim)

    return AnchorResolution(
        hs6=best_hs6, hs4=best_hs6[:4], method="semantic", confidence=best_sim
    )
