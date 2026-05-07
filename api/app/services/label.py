"""Label classifier per plan §4.5."""
from __future__ import annotations

from typing import Literal

from app.services.scorer import Score

Label = Literal["Exact Match", "Likely Match", "Partial Match", "Manual Review Required"]


def classify_label(score: Score, *, hs6_match: bool, semantic_pct: float) -> Label:
    if score.total < 40:
        return "Manual Review Required"
    if hs6_match and semantic_pct > 0.90:
        return "Exact Match"
    if hs6_match:
        return "Likely Match"
    if score.hs_prefix >= 20 or semantic_pct >= 0.6:
        return "Partial Match"
    return "Manual Review Required"
