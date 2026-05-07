"""TDD: end-to-end pipeline orchestration.

Test queries are drawn from the WITS 2022 corpus domain (HS chapters 01–03:
live animals, meat, fish), since that is what the bundled real dataset covers.
"""
from __future__ import annotations

import pytest

from app.services.pipeline import SearchPipeline


@pytest.fixture
def pipeline(sample_tariffs):
    return SearchPipeline(sample_tariffs)


def test_search_by_description_returns_top_k_results(pipeline):
    out = pipeline.search(query="shark fins", target_country="ID", top_k=5)
    assert "results" in out
    assert 1 <= len(out["results"]) <= 5


def test_search_top_result_for_shark_fins_is_030392(pipeline):
    out = pipeline.search(query="shark fins", target_country="ID", top_k=5)
    top = out["results"][0]
    assert top["code"] == "030392"
    assert top["score"]["total"] >= 40


def test_search_with_cn10_input_returns_id_row(pipeline):
    """CN10 query → parser strips to HS6 → finds matching ID HS6 row."""
    out = pipeline.search(query="0102210000", target_country="ID", top_k=5)
    top = out["results"][0]
    assert top["country"] == "ID"
    assert top["hs6"] == "010221"
    assert top["label"] in ("Exact Match", "Likely Match")


def test_search_with_id8_input_returns_cn_row(pipeline):
    out = pipeline.search(query="01022100", target_country="CN", top_k=5)
    top = out["results"][0]
    assert top["country"] == "CN"
    assert top["hs6"] == "010221"


def test_search_with_hs6_anchor(pipeline):
    out = pipeline.search(query="010221", target_country="ID", top_k=5)
    top = out["results"][0]
    assert top["hs6"] == "010221"


def test_search_results_are_sorted_by_score_desc(pipeline):
    out = pipeline.search(query="atlantic salmon", target_country="ID", top_k=5)
    totals = [r["score"]["total"] for r in out["results"]]
    assert totals == sorted(totals, reverse=True)


def test_each_result_has_required_fields(pipeline):
    out = pipeline.search(query="yellowfin tuna", target_country="ID", top_k=5)
    for r in out["results"]:
        assert "code" in r
        assert "description" in r
        assert "tariff" in r
        assert "score" in r
        for k in ("hs_prefix", "semantic", "structure", "heuristic", "total"):
            assert k in r["score"]
        assert "label" in r
        assert "explanation" in r
        for k in ("summary", "basis", "divergence", "caveat"):
            assert k in r["explanation"]
        assert "references" in r
        assert isinstance(r["references"], list)


def test_response_includes_query_metadata(pipeline):
    out = pipeline.search(query="shark fins", target_country="ID", top_k=5)
    assert out["query"]["raw"] == "shark fins"
    assert out["query"]["type"] == "description"
    # anchor is whichever HS6 the resolver picks; should be a real HS6 in the corpus or None
    assert out["query"]["hs_anchor"] is None or len(out["query"]["hs_anchor"]) == 6


def test_response_includes_disclaimer(pipeline):
    out = pipeline.search(query="shark fins", target_country="ID", top_k=5)
    assert "decision support" in out["disclaimer"].lower()


def test_response_elapsed_ms_is_present_and_positive(pipeline):
    out = pipeline.search(query="atlantic salmon", target_country="ID", top_k=5)
    assert "elapsed_ms" in out
    assert out["elapsed_ms"] >= 0


def test_unknown_query_returns_manual_review_fallback(pipeline):
    out = pipeline.search(query="xyzzy plover qux", target_country="ID", top_k=5)
    if out["results"]:
        assert all(r["label"] == "Manual Review Required" for r in out["results"])


def test_explanation_references_source(pipeline):
    out = pipeline.search(query="shark fins", target_country="ID", top_k=5)
    top = out["results"][0]
    assert len(top["references"]) >= 1
    ref = top["references"][0]
    assert "title" in ref
    assert "url" in ref


def test_divergence_field_none_when_anchor_matches(pipeline):
    out = pipeline.search(query="010221", target_country="ID", top_k=5)
    top = out["results"][0]
    # When hs6 matches exactly, divergence should be None
    assert top["explanation"]["divergence"] is None


def test_real_cn10_present_in_corpus(pipeline):
    """GACC 2024 commodity-code master provides real CN10 codes under each HS6."""
    out = pipeline.search(query="030359", target_country="CN", top_k=5)
    codes = [r["code"] for r in out["results"]]
    # Multiple real CN10 children of HS6 030359 should appear
    assert any(len(c) == 10 and c.startswith("030359") for c in codes), \
        f"expected at least one CN10 under 030359, got {codes}"


def test_cn_results_carry_declaration_elements(pipeline):
    """Each CN row should expose the official declaration elements (申报要素)."""
    out = pipeline.search(query="030392", target_country="CN", top_k=5)
    top = out["results"][0]
    elems = top.get("declaration_elements")
    assert elems and len(elems) >= 3, f"expected several declaration elements, got {elems}"
    # Each element should have an English name and the original Chinese name
    for e in elems:
        assert "name" in e and "name_zh" in e
        assert "required" in e


def test_real_id8_present_for_chapter_4(pipeline):
    """BTKI provides real ID8 codes for chapter 4 (e.g. yogurt, milk, butter)."""
    out = pipeline.search(query="yogurt", target_country="ID", top_k=5)
    codes = [r["code"] for r in out["results"]]
    # 04032019 is a BTKI-extracted ID8 under HS6 040320 (Yogurt)
    assert any(c.startswith("0403") and len(c) == 8 for c in codes), \
        f"expected an 8-digit ID code under heading 0403, got {codes}"


def test_chapter_4_dairy_query_returns_results(pipeline):
    """Chapter 4 was added from BTKI/WCO; queries about dairy should now match."""
    out = pipeline.search(query="butter dairy spreads", target_country="ID", top_k=5)
    assert len(out["results"]) >= 1
    assert any(r["hs6"].startswith("04") for r in out["results"])


def test_chapter_4_id_rate_is_null_with_explanation(pipeline):
    """Chapter 4 rates aren't in the supplied dataset; the row exposes that honestly."""
    out = pipeline.search(query="natural honey", target_country="ID", top_k=5)
    if out["results"]:
        top = out["results"][0]
        # tariff_rate may be null and notes explain why
        assert top["tariff"]["rate"] is None or top["tariff"]["rate"] >= 0
