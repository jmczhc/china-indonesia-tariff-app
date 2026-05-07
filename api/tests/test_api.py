"""Contract tests for FastAPI routes (TestClient)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(sample_tariffs):
    app = create_app(corpus=sample_tariffs)
    return TestClient(app)


def test_health_endpoint(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "data_manifest" in body


def test_search_basic_description(client):
    r = client.post(
        "/api/search",
        json={"query": "shark fins", "target_country": "ID", "top_k": 5},
    )
    assert r.status_code == 200
    body = r.json()
    assert "results" in body
    assert len(body["results"]) <= 5
    assert body["target_country"] == "ID"
    assert "disclaimer" in body


def test_search_with_cn10_returns_id_match(client):
    r = client.post(
        "/api/search",
        json={"query": "0102210000", "target_country": "ID", "top_k": 5},
    )
    assert r.status_code == 200
    body = r.json()
    top = body["results"][0]
    assert top["hs6"] == "010221"
    assert top["label"] in ("Exact Match", "Likely Match")


def test_search_invalid_input_returns_400(client):
    r = client.post(
        "/api/search",
        json={"query": "", "target_country": "ID", "top_k": 5},
    )
    assert r.status_code == 400
    body = r.json()
    assert body["error"]["code"] == "INVALID_INPUT"


def test_search_missing_target_country_returns_422(client):
    r = client.post("/api/search", json={"query": "salmon"})
    assert r.status_code == 422


def test_search_top_k_default_is_5(client):
    r = client.post(
        "/api/search",
        json={"query": "atlantic salmon", "target_country": "ID"},
    )
    assert r.status_code == 200
    body = r.json()
    assert len(body["results"]) <= 5


def test_explain_endpoint_returns_row_with_source(client):
    # Use a code that's stable across OCR coverage levels: chapter-3 fish (no BTKI ch.3)
    r = client.get("/api/explain/030392?country=ID")
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == "030392"
    assert body["country"] == "ID"
    assert "source_url" in body or "references" in body


def test_explain_unknown_code_returns_404(client):
    r = client.get("/api/explain/999999?country=ID")
    assert r.status_code == 404


def test_search_response_schema_full(client):
    r = client.post(
        "/api/search",
        json={"query": "atlantic salmon", "target_country": "ID", "top_k": 5},
    )
    body = r.json()
    assert "query" in body
    assert "target_country" in body
    assert "results" in body
    assert "disclaimer" in body
    assert "elapsed_ms" in body
    top = body["results"][0]
    for k in ("code", "description", "tariff", "score", "label", "explanation", "references"):
        assert k in top
