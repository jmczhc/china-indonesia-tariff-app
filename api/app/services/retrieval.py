"""Hybrid retrieval engine.

Given a parsed query (raw text + optional HS6/HS4 anchor) and a target country,
produce a candidate set by UNION'ing:
  1. structured rows whose hs6 == anchor (or hs4 fallback)
  2. semantic top-N rows by TF cosine similarity

Both are country-scoped. Results are deduplicated on `code`.
"""
from __future__ import annotations

from typing import Iterable, Optional

from app.services.embedder import similarity


class RetrievalEngine:
    def __init__(self, corpus: Iterable[dict]):
        self.corpus: list[dict] = list(corpus)

    def _country_rows(self, country: str) -> list[dict]:
        return [r for r in self.corpus if r.get("country") == country]

    def retrieve(
        self,
        *,
        query_text: str,
        target_country: str,
        hs6: Optional[str],
        hs4: Optional[str],
        top_k: int = 50,
    ) -> list[dict]:
        rows = self._country_rows(target_country)
        if not rows:
            return []

        seen: set[str] = set()
        out: list[dict] = []

        # 1) Structured filter — HS6 then HS4 fallback
        anchor_rows: list[dict] = []
        if hs6:
            anchor_rows = [r for r in rows if r.get("hs6") == hs6]
        if not anchor_rows and hs4:
            anchor_rows = [r for r in rows if r.get("hs6", "").startswith(hs4)]

        for r in anchor_rows:
            code = r["code"]
            if code in seen:
                continue
            seen.add(code)
            out.append(r)

        # 2) Semantic candidates — only when we have a query string
        if query_text and query_text.strip():
            scored = []
            for r in rows:
                if r["code"] in seen:
                    continue
                text = " ".join(
                    filter(None, (r.get("description"), r.get("description_local")))
                )
                s = similarity(query_text, text)
                if s > 0:
                    scored.append((s, r))
            scored.sort(key=lambda x: x[0], reverse=True)
            for _, r in scored:
                if len(out) >= top_k:
                    break
                if r["code"] in seen:
                    continue
                seen.add(r["code"])
                out.append(r)

        return out[:top_k]
