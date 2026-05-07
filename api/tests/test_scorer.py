"""TDD: deterministic 4-component scorer + label classifier."""
from __future__ import annotations

import pytest

from app.services.scorer import Score, score_candidate
from app.services.label import classify_label


# ---------- HS prefix component ----------

def test_hs_prefix_score_full_when_hs6_matches():
    s = score_candidate(
        query_hs6="851762",
        query_hs4="8517",
        candidate={"hs6": "851762", "code": "85176200", "country": "ID",
                   "description": "machines"},
        query_text="router",
        query_kind="description",
    )
    assert s.hs_prefix == 40


def test_hs_prefix_score_when_only_hs4_matches():
    s = score_candidate(
        query_hs6="851762",
        query_hs4="8517",
        candidate={"hs6": "851799", "code": "85179900", "country": "ID",
                   "description": "other"},
        query_text="other apparatus",
        query_kind="description",
    )
    assert s.hs_prefix == 20


def test_hs_prefix_score_when_only_hs2_matches():
    s = score_candidate(
        query_hs6="851762",
        query_hs4="8517",
        candidate={"hs6": "853890", "code": "85389000", "country": "ID",
                   "description": "boards"},
        query_text="electrical board",
        query_kind="description",
    )
    assert s.hs_prefix == 8


def test_hs_prefix_zero_when_no_match():
    s = score_candidate(
        query_hs6="851762",
        query_hs4="8517",
        candidate={"hs6": "640399", "code": "64039900", "country": "ID",
                   "description": "shoes"},
        query_text="leather shoes",
        query_kind="description",
    )
    assert s.hs_prefix == 0


def test_hs_prefix_zero_when_query_anchor_unknown():
    s = score_candidate(
        query_hs6=None,
        query_hs4=None,
        candidate={"hs6": "851762", "code": "85176200", "country": "ID",
                   "description": "machines"},
        query_text="something obscure",
        query_kind="description",
    )
    assert s.hs_prefix == 0


# ---------- Semantic component ----------

def test_semantic_score_high_for_overlapping_text():
    s = score_candidate(
        query_hs6="851713",
        query_hs4="8517",
        candidate={
            "hs6": "851713",
            "code": "85171300",
            "country": "ID",
            "description": "Smartphones cellular telephones for wireless networks",
        },
        query_text="smartphone cellular",
        query_kind="description",
    )
    assert s.semantic > 15  # solid overlap should clear half-credit


def test_semantic_score_zero_for_unrelated_text():
    s = score_candidate(
        query_hs6=None,
        query_hs4=None,
        candidate={"hs6": "640399", "code": "64039900", "country": "ID",
                   "description": "leather footwear"},
        query_text="xyzzy gibberish",
        query_kind="description",
    )
    assert s.semantic == 0


# ---------- Structure component ----------

def test_structure_full_when_anchor_agrees_and_lengths_correct():
    s = score_candidate(
        query_hs6="851762",
        query_hs4="8517",
        candidate={
            "hs6": "851762",
            "code": "85176200",  # 8 digits → ID expected length
            "country": "ID",
            "description": "machines",
            "tariff_type": "ad valorem",
        },
        query_text="router",
        query_kind="description",
    )
    assert s.structure == 20


def test_structure_penalty_when_code_length_wrong_for_country():
    s = score_candidate(
        query_hs6="851762",
        query_hs4="8517",
        candidate={
            "hs6": "851762",
            "code": "8517620000",  # 10 digits but ID expected to be 8
            "country": "ID",
            "description": "machines",
            "tariff_type": "ad valorem",
        },
        query_text="router",
        query_kind="description",
    )
    assert s.structure < 20


# ---------- Total ----------

def test_total_is_sum_of_components_clipped_0_100():
    s = Score(hs_prefix=40, semantic=30, structure=20, heuristic=10)
    assert s.total == 100

    s2 = Score(hs_prefix=0, semantic=0, structure=0, heuristic=0)
    assert s2.total == 0


def test_score_returned_is_score_dataclass():
    s = score_candidate(
        query_hs6="851762",
        query_hs4="8517",
        candidate={"hs6": "851762", "code": "85176200", "country": "ID",
                   "description": "machines"},
        query_text="router",
        query_kind="description",
    )
    assert isinstance(s, Score)
    for field in ("hs_prefix", "semantic", "structure", "heuristic", "total"):
        assert hasattr(s, field)


# ---------- Label classifier ----------

def test_label_exact_match():
    s = Score(hs_prefix=40, semantic=29, structure=20, heuristic=10)
    assert classify_label(s, hs6_match=True, semantic_pct=0.95) == "Exact Match"


def test_label_likely_match_when_hs6_matches_but_semantic_lower():
    s = Score(hs_prefix=40, semantic=15, structure=20, heuristic=5)
    assert classify_label(s, hs6_match=True, semantic_pct=0.5) == "Likely Match"


def test_label_partial_match_via_hs4():
    s = Score(hs_prefix=20, semantic=10, structure=10, heuristic=3)
    assert classify_label(s, hs6_match=False, semantic_pct=0.3) == "Partial Match"


def test_label_partial_match_via_semantic_only():
    # Total >= 40 (spec §3.7 reserves <40 for Manual Review) and only semantic signal
    s = Score(hs_prefix=0, semantic=25, structure=15, heuristic=3)
    assert classify_label(s, hs6_match=False, semantic_pct=0.65) == "Partial Match"


def test_label_manual_review_when_total_below_40():
    s = Score(hs_prefix=8, semantic=5, structure=5, heuristic=1)
    assert classify_label(s, hs6_match=False, semantic_pct=0.2) == "Manual Review Required"


def test_label_manual_review_when_no_anchor_and_low_semantic():
    s = Score(hs_prefix=0, semantic=10, structure=0, heuristic=0)
    assert classify_label(s, hs6_match=False, semantic_pct=0.2) == "Manual Review Required"
