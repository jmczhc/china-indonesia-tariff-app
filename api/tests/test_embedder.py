"""TDD: TF-cosine embedder primitives."""
from __future__ import annotations

from app.services.embedder import best_match, cosine, similarity, tokenize, vectorize


def test_tokenize_lowercases_and_splits():
    assert tokenize("Hello, World!") == ["hello", "world"]


def test_tokenize_simple_stemming_strips_trailing_s():
    toks = tokenize("Smartphones cellular telephones")
    assert "smartphone" in toks
    assert "telephone" in toks


def test_tokenize_does_not_strip_double_s():
    toks = tokenize("brass class")
    assert "brass" in toks
    assert "class" in toks


def test_tokenize_keeps_short_tokens_as_is():
    # tokens < 4 chars don't get stemmed
    toks = tokenize("is as")
    assert toks == ["is", "as"]


def test_cosine_identical_strings_is_one():
    v = vectorize("wireless earbuds with mic")
    assert abs(cosine(v, v) - 1.0) < 1e-9


def test_cosine_unrelated_is_zero():
    a = vectorize("wireless earbuds")
    b = vectorize("leather shoes")
    assert cosine(a, b) == 0.0


def test_cosine_partial_overlap_is_between_0_and_1():
    a = vectorize("wireless earbuds")
    b = vectorize("wireless headphones")
    s = cosine(a, b)
    assert 0.0 < s < 1.0


def test_similarity_is_symmetric():
    a = "wireless earbuds for phone"
    b = "phone earbuds wireless"
    assert abs(similarity(a, b) - similarity(b, a)) < 1e-9


def test_best_match_picks_most_similar_doc():
    docs = ["leather shoes", "wireless smartphone", "tea bags"]
    idx, sim = best_match("smartphone", docs)
    assert idx == 1
    assert sim > 0.0


def test_best_match_returns_neg1_for_empty_documents():
    idx, sim = best_match("anything", [])
    assert idx == -1
    assert sim == 0.0
