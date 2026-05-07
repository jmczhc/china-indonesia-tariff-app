"""TDD: HS anchor resolution. Maps every input type to a 6-digit HS code (or None)."""
from __future__ import annotations

from app.services.anchor import AnchorResolution, resolve_anchor
from app.services.parser import parse_input


def test_cn10_anchor_is_first_six_digits():
    res = resolve_anchor(parse_input("8517620000"))
    assert res.hs6 == "851762"
    assert res.confidence == 1.0
    assert res.method == "code_prefix"


def test_id8_anchor_is_first_six_digits():
    res = resolve_anchor(parse_input("85176200"))
    assert res.hs6 == "851762"
    assert res.confidence == 1.0


def test_hs6_anchor_is_identity():
    res = resolve_anchor(parse_input("851762"))
    assert res.hs6 == "851762"
    assert res.confidence == 1.0


def test_hs4_yields_no_hs6_anchor():
    res = resolve_anchor(parse_input("8517"))
    assert res.hs6 is None
    assert res.hs4 == "8517"
    assert res.method == "code_prefix"


def test_description_resolves_via_lookup_when_provided(sample_tariffs):
    # Pass the corpus so the resolver can look up the closest HS6.
    res = resolve_anchor(parse_input("shark fins"), corpus=sample_tariffs)
    assert res.hs6 == "030392"
    assert res.method == "semantic"
    assert 0.0 <= res.confidence <= 1.0


def test_description_returns_none_when_no_corpus():
    res = resolve_anchor(parse_input("anything"), corpus=None)
    assert res.hs6 is None


def test_description_returns_none_when_low_similarity(sample_tariffs):
    res = resolve_anchor(parse_input("xyzzy nonsense gibberish"), corpus=sample_tariffs)
    # Similarity should be below threshold => None
    assert res.hs6 is None


def test_anchor_resolution_has_all_fields():
    res = resolve_anchor(parse_input("851762"))
    assert isinstance(res, AnchorResolution)
    assert hasattr(res, "hs6")
    assert hasattr(res, "hs4")
    assert hasattr(res, "method")
    assert hasattr(res, "confidence")
