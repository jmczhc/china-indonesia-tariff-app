"""End-to-end search pipeline orchestrating the modular services.

Stages: parse → resolve_anchor → retrieve → score → label → explain → format.
"""
from __future__ import annotations

import time
from typing import Iterable, Optional

from app.services.anchor import resolve_anchor
from app.services.explainer import explain
from app.services.label import classify_label
from app.services.parser import parse_input
from app.services.retrieval import RetrievalEngine
from app.services.scorer import score_candidate, semantic_pct

DISCLAIMER = (
    "Decision support only — not a binding customs classification. "
    "Data sources: China GACC 2024 commodity-code master (real CN10 + MFN + "
    "VAT + declaration elements, effective 2024-01-01), WITS 2022 (English "
    "descriptions + bilateral applied rates), Indonesia BTKI 2022 chapters 1, "
    "2, 4 (real ID8). Always confirm against current official schedules at "
    "http://www.customs.gov.cn/ and https://insw.go.id/ ."
)


class SearchPipeline:
    def __init__(self, corpus: Iterable[dict]):
        self.corpus = list(corpus)
        self.retrieval = RetrievalEngine(self.corpus)

    def search(self, *, query: str, target_country: str, top_k: int = 5) -> dict:
        t0 = time.perf_counter()

        parsed = parse_input(query)
        anchor = resolve_anchor(parsed, corpus=self.corpus)

        # For description queries, the "search text" is the description itself;
        # for code queries, use the canonical description from the source row
        # (if known) so semantic comparison still has signal.
        search_text = self._effective_text(parsed.value, parsed.kind)

        candidates = self.retrieval.retrieve(
            query_text=search_text,
            target_country=target_country,
            hs6=anchor.hs6,
            hs4=anchor.hs4,
            top_k=50,
        )

        scored = []
        for cand in candidates:
            score = score_candidate(
                query_hs6=anchor.hs6,
                query_hs4=anchor.hs4,
                candidate=cand,
                query_text=search_text,
                query_kind=parsed.kind,
            )
            sem = semantic_pct(search_text, cand)
            hs6_match = bool(anchor.hs6 and cand.get("hs6") == anchor.hs6)
            label = classify_label(score, hs6_match=hs6_match, semantic_pct=sem)
            explanation = explain(
                query_text=search_text,
                query_hs6=anchor.hs6,
                candidate=cand,
                score=score,
                label=label,
                semantic_pct=sem,
            )
            scored.append((score.total, score, cand, label, explanation))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[:top_k]

        results = []
        for _, score, cand, label, explanation in top:
            results.append(self._format_result(cand, score, label, explanation))

        if not results:
            results = [self._fallback_result(query, target_country)]

        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        return {
            "query": {
                "raw": query,
                "type": parsed.kind,
                "hs_anchor": anchor.hs6,
            },
            "target_country": target_country,
            "results": results,
            "disclaimer": DISCLAIMER,
            "elapsed_ms": elapsed_ms,
        }

    # ------------------------------------------------------------------ helpers

    def _effective_text(self, value: str, kind: str) -> str:
        """For code-shaped queries, look up the description so semantic still works."""
        if kind == "description":
            return value
        for row in self.corpus:
            code = row.get("code", "")
            hs6 = row.get("hs6", "")
            if value in (code, hs6) or code.startswith(value):
                return row.get("description", value) or value
        return value

    def _format_result(self, cand: dict, score, label: str, explanation: dict) -> dict:
        result = {
            "code": cand["code"],
            "country": cand.get("country"),
            "hs6": cand.get("hs6"),
            "cn8": cand.get("cn8"),
            "description": cand.get("description"),
            "description_local": cand.get("description_local"),
            "tariff": {
                "rate": cand.get("tariff_rate"),
                "type": cand.get("tariff_type"),
                "notes": cand.get("notes"),
                "vat_rate": cand.get("vat_rate"),
                "general_rate": cand.get("general_rate"),
                "provisional_rate": cand.get("provisional_rate"),
                "applied_rate_partner": cand.get("applied_rate_partner"),
            },
            "score": {
                "total": round(score.total, 2),
                "hs_prefix": score.hs_prefix,
                "semantic": score.semantic,
                "structure": score.structure,
                "heuristic": score.heuristic,
            },
            "label": label,
            "explanation": explanation,
            "declaration_elements": cand.get("declaration_elements", []),
            "references": [
                {
                    "title": cand.get("source_doc", "Tariff Source"),
                    "url": cand.get("source_url", ""),
                }
            ],
        }
        return result

    def _fallback_result(self, query: str, target_country: str) -> dict:
        return {
            "code": None,
            "country": target_country,
            "hs6": None,
            "description": "No candidates found.",
            "description_local": None,
            "tariff": {"rate": None, "type": None, "notes": None},
            "score": {"total": 0, "hs_prefix": 0, "semantic": 0, "structure": 0, "heuristic": 0},
            "label": "Manual Review Required",
            "explanation": {
                "summary": (
                    f"No candidate found for query '{query}' in {target_country}. "
                    "Try a more specific description or provide an HS code."
                ),
                "basis": ["no_candidate"],
                "divergence": None,
                "caveat": (
                    "This match is decision support only and does not constitute a binding "
                    "customs classification."
                ),
            },
            "references": [],
        }
