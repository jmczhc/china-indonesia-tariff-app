"""Input parser: classifies a raw query as cn10 / id8 / hs6 / hs4 / description."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

QueryKind = Literal["cn10", "id8", "hs6", "hs4", "description"]


@dataclass(frozen=True)
class ParsedQuery:
    kind: QueryKind
    value: str


_CODE_STRIP_RE = re.compile(r"[\s.\-_]")


def parse_input(raw: str) -> ParsedQuery:
    if raw is None or not raw.strip():
        raise ValueError("query must be non-empty")

    raw = raw.strip()
    digits_only = _CODE_STRIP_RE.sub("", raw)

    # Pure-digit code paths
    if digits_only.isdigit():
        n = len(digits_only)
        if n == 10:
            return ParsedQuery(kind="cn10", value=digits_only)
        if n == 8:
            return ParsedQuery(kind="id8", value=digits_only)
        if n == 6:
            return ParsedQuery(kind="hs6", value=digits_only)
        if n == 4:
            return ParsedQuery(kind="hs4", value=digits_only)
        # Unusual digit lengths fall through to description

    return ParsedQuery(kind="description", value=raw)
