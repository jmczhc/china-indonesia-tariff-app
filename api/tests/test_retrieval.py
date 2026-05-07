"""TDD: hybrid retrieval — HS prefix candidates UNION semantic candidates, country-filtered.

Test queries reflect the bundled WITS 2022 corpus (HS chapters 01–03).
"""
from __future__ import annotations

import pytest

from app.services.retrieval import RetrievalEngine


@pytest.fixture
def engine(sample_tariffs):
    return RetrievalEngine(sample_tariffs)


def test_country_filter_excludes_other_country(engine):
    cands = engine.retrieve(query_text="atlantic salmon", target_country="ID", hs6=None, hs4=None)
    assert all(c["country"] == "ID" for c in cands)


def test_hs6_prefix_returns_target_country_match(engine):
    cands = engine.retrieve(query_text="", target_country="ID", hs6="010221", hs4="0102")
    codes = [c["code"] for c in cands]
    # The retrieved row may carry the real ID8 code (01022100) when BTKI provided it,
    # or fall back to HS6 (010221) otherwise. Both indicate the same product line.
    assert any(c.startswith("010221") for c in codes), f"expected an 010221 code, got {codes}"


def test_semantic_retrieval_finds_match_without_anchor(engine):
    cands = engine.retrieve(
        query_text="shark fins",
        target_country="ID",
        hs6=None,
        hs4=None,
    )
    codes = [c["code"] for c in cands]
    assert "030392" in codes


def test_hs4_fallback_widens_when_no_hs6_match(engine):
    # heading 0302 = Fish, fresh or chilled. Specific HS6 030214 (Atlantic salmon) should appear.
    cands = engine.retrieve(
        query_text="salmon",
        target_country="ID",
        hs6=None,
        hs4="0302",
    )
    codes = [c["code"] for c in cands]
    assert "030214" in codes


def test_retrieve_returns_list_of_dicts(engine):
    cands = engine.retrieve(
        query_text="atlantic salmon",
        target_country="ID",
        hs6="030214",
        hs4="0302",
    )
    assert isinstance(cands, list)
    assert all(isinstance(c, dict) for c in cands)


def test_retrieve_caps_candidate_count(engine):
    cands = engine.retrieve(
        query_text="fish",
        target_country="ID",
        hs6=None,
        hs4=None,
        top_k=3,
    )
    assert len(cands) <= 3


def test_retrieve_unions_anchor_and_semantic_results(engine):
    # Both signals point to 030392 — should appear once (deduplicated)
    cands = engine.retrieve(
        query_text="shark fins",
        target_country="ID",
        hs6="030392",
        hs4="0303",
    )
    codes = [c["code"] for c in cands]
    assert codes.count("030392") == 1


def test_unknown_country_yields_empty(engine):
    cands = engine.retrieve(
        query_text="anything",
        target_country="ZZ",
        hs6=None,
        hs4=None,
    )
    assert cands == []
