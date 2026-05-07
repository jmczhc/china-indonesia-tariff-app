# Plan: China–Indonesia Automated Tariff Mapping Web App

> Implementation plan derived from `specification.md`. Designed for a 1-week build using lightweight, AI-first tooling and a TDD workflow.

---

## 0. Guiding Principles

- **Speed over sophistication**: choose tools with minimal ceremony.
- **Explainability first**: every score component must be inspectable.
- **Hybrid retrieval**: structured filter (HS prefix) → semantic rerank → LLM explanation.
- **Deterministic core, probabilistic edges**: scoring is a pure function; only explanations call the LLM.
- **TDD**: every scoring component and retrieval step has a test before code.

---

## 1. System Architecture

### 1.1 High-Level Diagram

```
┌──────────────────────────┐
│  Next.js Frontend (UI)   │
│  - Search box            │
│  - Top-5 result cards    │
│  - Match details drawer  │
└───────────┬──────────────┘
            │ HTTPS / JSON
            ▼
┌──────────────────────────┐
│  FastAPI Backend         │
│  /api/search             │
│  /api/explain            │
│  /api/health             │
└───────────┬──────────────┘
            │
   ┌────────┴─────────┬──────────────────────┐
   ▼                  ▼                      ▼
┌────────────┐  ┌──────────────┐    ┌─────────────────┐
│ Input      │  │ Retrieval    │    │ Explainer       │
│ Parser /   │  │ Engine       │    │ (LLM)           │
│ HS Anchor  │  │ (SQL+Vector) │    │                 │
└────────────┘  └──────┬───────┘    └─────────────────┘
                       │
              ┌────────┴───────┐
              ▼                ▼
       ┌────────────┐   ┌──────────────┐
       │ SQLite DB  │   │ ChromaDB     │
       │ (tariffs)  │   │ (embeddings) │
       └────────────┘   └──────────────┘
```

### 1.2 Component Responsibilities

| Component | Responsibility |
|-----------|----------------|
| Frontend | Capture query, render top-5 with explanations, drawer for source citations. |
| API Layer | Validate input, orchestrate pipeline, return ranked results. |
| Input Parser | Detect input type (description / HS6 / CN10 / ID8). |
| HS Anchor Resolver | Map every input to a 6-digit HS code (or `null` → fallback). |
| Retrieval Engine | Combine HS prefix lookup + vector similarity. |
| Scorer | Deterministic 0–100 score with named components. |
| Explainer | LLM-produced reasoning grounded in retrieved rows. |
| Data Layer | SQLite (structured tariff rows) + ChromaDB (description embeddings). |

---

## 2. Tech Stack (1-week feasible)

| Layer | Choice | Why |
|-------|--------|-----|
| Frontend | **Next.js 14 (App Router) + React + TailwindCSS + shadcn/ui** | Single command bootstrap, ready-made components. |
| Backend | **Python 3.11 + FastAPI + Uvicorn** | Fastest path for AI integration; auto-generated OpenAPI docs. |
| Structured DB | **SQLite** (file-based, via SQLAlchemy) | Zero-ops; portable; sufficient for demo dataset (~10k–100k rows). |
| Vector DB | **ChromaDB (persistent local)** | Embedded, no server, simple Python API. |
| Embeddings | **`text-embedding-3-small`** (OpenAI) with **fallback `sentence-transformers/all-MiniLM-L6-v2`** | Cheap + fast; offline fallback ensures demo always runs. |
| LLM (explanations only) | **`gpt-4o-mini`** | Cheap, low latency, JSON-mode supported. |
| Orchestration | Plain Python service classes (no LangChain) | Fewer abstractions = fewer bugs in 1 week. |
| Testing | **pytest + pytest-asyncio** (backend), **Vitest + React Testing Library** (frontend), **Playwright** (1 smoke E2E). |
| Dev tooling | Ruff, Black, mypy (loose), ESLint, Prettier. |
| Packaging | Docker Compose (`web`, `api`) for easy demo. |
| Deployment (optional) | Render or Fly.io free tier. |

---

## 3. Data Pipeline (RAG Design)

### 3.1 Source Inventory

| Source | Format | Coverage |
|--------|--------|----------|
| China Customs Tariff Schedule (MOF/GACC) | PDF / Excel | 10-digit CN codes + descriptions + MFN rate |
| Indonesia BTKI/AHTN Tariff Book | PDF / Excel | 8-digit ID codes + descriptions + MFN rate |
| WTO HS 2022 reference table | CSV | Canonical 6-digit anchors + EN descriptions |
| Optional: WCO/Trade Map glossary | CSV | Synonyms / cross-walks |

### 3.2 Normalized Schema (`tariff_items`)

```
code           TEXT  PRIMARY KEY        -- e.g. "8517120000"
country        TEXT  CHECK in ('CN','ID')
hs2            TEXT                     -- "85"
hs4            TEXT                     -- "8517"
hs6            TEXT  INDEXED            -- "851712"
description    TEXT                     -- normalized EN
description_local TEXT                  -- ZH / ID original
tariff_rate    REAL                     -- percent or specific
tariff_type    TEXT                     -- "ad valorem" / "specific" / "compound"
notes          TEXT                     -- e.g. WTO reductions, FTA
source_url     TEXT
source_doc     TEXT
last_updated   DATE
```

`hs_reference` table mirrors the WTO HS6 list (canonical EN descriptions).

### 3.3 Ingestion Steps (one-shot ETL script)

1. **Extract** — parse each source (Excel via pandas; PDFs via `pdfplumber` only if needed).
2. **Translate** — ZH/ID descriptions → EN via `gpt-4o-mini` (cached on disk; only run once).
3. **Normalize** — strip punctuation, lowercase, expand abbreviations (`pcs` → `pieces`).
4. **Validate** — assert 10-digit for CN, 8-digit for ID, hs6 prefix consistent.
5. **Load SQL** — bulk insert into SQLite.
6. **Embed** — concatenate `description + description_local + hs6_canonical_desc`, embed, upsert into ChromaDB with metadata `{code, country, hs6}`.
7. **Snapshot** — write `data/processed/manifest.json` with row counts and source URLs (used in `/api/health` and result `references` field).

### 3.4 Retrieval Strategy

For each query:

1. **Determine target country**: opposite of detected source (default both if description-only).
2. **Hard filter** by `country = target`.
3. **HS prefix candidate set**: rows with `hs6 = anchor` (fallback `hs4 = anchor[:4]` if <5 hits).
4. **Semantic candidate set**: top-50 vector neighbors filtered by `country`.
5. **Union** the two sets → 50–100 candidates → pass to scorer.
6. Final top-5 selected post-scoring.

### 3.5 Caching

- Query → result cached in SQLite (`query_cache` table, key = sha256 of normalized input + target).
- TTL: 7 days. Demo-friendly determinism + lower LLM spend.

---

## 4. Matching + Scoring Implementation Plan

### 4.1 Pipeline Stages

```
parse_input → resolve_hs_anchor → retrieve_candidates
  → score(candidate, query_ctx) → rank → label → explain → format
```

### 4.2 Input Parser

```python
def parse_input(raw: str) -> ParsedQuery:
    # Returns one of: {"type": "cn10"|"id8"|"hs6"|"description", "value": str}
```

Rules:
- 10 digits → CN local.
- 8 digits → ID local.
- 6 digits → HS6.
- 4 digits → HS4 (treated as broad query).
- Else → free-text description.

### 4.3 HS Anchor Resolver

| Input type | Resolution |
|------------|------------|
| `cn10` / `id8` | `hs6 = code[:6]` (DB lookup confirms). |
| `hs6` | identity. |
| `hs4` | None → only semantic search will run. |
| `description` | Embedding → top-1 HS6 from `hs_reference` IF cosine ≥ 0.55, else None. |

If anchor is `None` → still proceed with semantic-only retrieval, but cap HS prefix score to 0.

### 4.4 Scoring Model (deterministic, total = 100)

```python
@dataclass
class Score:
    hs_prefix: float       # 0–40
    semantic: float        # 0–30
    structure: float       # 0–20
    heuristic: float       # 0–10
    total: float           # sum, clipped 0–100
```

Component formulas:

- **HS Prefix (0–40)**
  - HS6 match: 40
  - HS4 match: 20
  - HS2 match: 8
  - else: 0

- **Semantic (0–30)**
  - `30 * max(0, cosine_sim)` where cosine is between query embedding and candidate embedding.

- **Structure (0–20)**
  - Both sides have HS6 anchor and they agree: 20
  - Tariff type populated and consistent (both ad valorem): +0 (already counted in agreement); else −5.
  - Code length matches expected (CN10/ID8): +0 / else −5.
  - Floor at 0.

- **Heuristic (0–10)**
  - +5 if candidate description shares ≥3 noun tokens with query.
  - +3 if HS6 anchor is unique within country (no sibling 8/10-digits).
  - −5 if multiple unrelated HS4 anchors tie (ambiguity penalty).
  - Clipped 0–10.

### 4.5 Match Label Rules

```python
def label(score: Score, hs6_match: bool, semantic_pct: float) -> str:
    if hs6_match and semantic_pct > 0.90: return "Exact Match"
    if hs6_match: return "Likely Match"
    if score.hs_prefix >= 20 or semantic_pct >= 0.6: return "Partial Match"
    return "Manual Review Required"
```

Override: `total < 40` OR no anchor + low semantic → **Manual Review Required**.

### 4.6 One-to-Many

The retrieval set is country-scoped; same source code may yield multiple target candidates with distinct HS6 children — each is scored independently and ranked. No deduplication on HS6 prefix at output (we want diversity).

### 4.7 Divergence Detection

When best target HS6 ≠ source HS6 (or differs at HS4) the explanation template is forced to include a "Divergence" sentence stating the level of divergence and the country-specific extension that caused it.

### 4.8 Explanation Generation (LLM)

- Prompt template includes: query, candidate row, score breakdown, divergence flag, source URL.
- `response_format={"type":"json_object"}` to force structured `{summary, basis, divergence, caveat}`.
- Temperature 0.2.
- Hard rule: explanation must reference the source document; if missing, re-prompt once, else mark `"Manual Review Required"`.

### 4.9 Fallback

`SearchResult` always includes a `disclaimer` field: *"Decision support only — not a binding customs classification."*

---

## 5. API Design

Base URL: `/api`

### 5.1 `POST /api/search`

**Request**
```json
{
  "query": "wireless earbuds",
  "source_country": "CN",          // optional
  "target_country": "ID",          // required
  "top_k": 5
}
```

**Response**
```json
{
  "query": { "raw": "wireless earbuds", "type": "description", "hs_anchor": "851762" },
  "target_country": "ID",
  "results": [
    {
      "code": "85176200",
      "description": "Machines for the reception/transmission of voice...",
      "tariff": { "rate": 5.0, "type": "ad valorem", "notes": "MFN" },
      "score": {
        "total": 87,
        "hs_prefix": 40,
        "semantic": 26,
        "structure": 16,
        "heuristic": 5
      },
      "label": "Likely Match",
      "explanation": {
        "summary": "...",
        "basis": ["hs6_match", "semantic_overlap"],
        "divergence": null,
        "caveat": "..."
      },
      "references": [
        { "title": "BTKI 2022 Chapter 85", "url": "https://..." }
      ]
    }
  ],
  "disclaimer": "Decision support only — not a binding customs classification.",
  "elapsed_ms": 412
}
```

### 5.2 `GET /api/explain/{code}?country=ID`

Returns the cached row + raw source citation for drill-down view.

### 5.3 `GET /api/health`

```json
{ "status": "ok", "data_manifest": { "cn_rows": 8120, "id_rows": 11045, "last_ingested": "2026-05-04" } }
```

### 5.4 Error Model

```json
{ "error": { "code": "INVALID_INPUT", "message": "...", "field": "query" } }
```

Codes: `INVALID_INPUT`, `NO_ANCHOR`, `EMPTY_RESULTS`, `LLM_UNAVAILABLE` (still returns deterministic results, omits explanation summary).

### 5.5 Rate Limiting

In-memory token bucket — 30 req/min/IP. Demo only.

---

## 6. Frontend Structure

### 6.1 Pages / Routes

| Route | Purpose |
|-------|---------|
| `/` | Landing + search box. |
| `/search?q=...&to=ID` | Results list (server component triggers API). |
| `/about` | Methodology + disclaimer. |

### 6.2 Component Tree

```
app/
├── layout.tsx                   # nav + disclaimer banner
├── page.tsx                     # SearchHero
└── search/
    ├── page.tsx                 # ResultsView (server)
    └── components/
        ├── SearchBar.tsx        # input + country toggle
        ├── ResultCard.tsx       # code, label badge, score bar, summary
        ├── ScoreBreakdown.tsx   # 4 sub-scores progress bars
        ├── ExplanationPanel.tsx # divergence + caveat
        ├── ReferenceList.tsx    # citation links
        └── EmptyState.tsx
lib/
├── api.ts                       # typed fetch wrappers
└── types.ts                     # SearchResponse types
```

### 6.3 UI States

- Loading skeleton on result cards.
- Empty / `Manual Review Required` shown as a yellow callout with reasons.
- Score bar color: ≥80 green, 60–79 blue, 40–59 amber, <40 red.
- Drawer (shadcn `Sheet`) opens on "View source" → calls `/api/explain`.

### 6.4 Accessibility / Perf

- Form labelled for screen readers.
- Server components for the heavy result fetch; client components only for interactivity.
- No images > avatar; everything renders < 1s on cached query.

---

## 7. Testing Strategy (TDD)

### 7.1 Test Pyramid

```
        ┌──────────────────┐
        │ 1× Playwright    │   end-to-end: type query → see top-5
        ├──────────────────┤
        │ ~10 API tests    │   FastAPI TestClient
        ├──────────────────┤
        │ ~30 unit tests   │   parser, anchor, scorer, label, retrieval
        └──────────────────┘
```

### 7.2 TDD Loop per Module

Order of implementation (write tests first, in this order):

1. **Input parser** — table-driven tests for each input type incl. malformed.
2. **HS anchor resolver** — fixtures with known CN/ID codes; description→HS6 only via mocked embedder.
3. **Score components** — pure functions, exhaustive cases per formula bucket.
4. **Label classifier** — boundary cases (40, 90, etc.).
5. **Retrieval engine** — uses an in-memory fixture DB (10 CN rows + 10 ID rows + canned embeddings); asserts candidate set composition.
6. **Pipeline orchestration** — integrates above with a stubbed LLM.
7. **API contract** — request/response schema, error shape, top-k boundary, deterministic ordering with fixed seed.

### 7.3 Test Fixtures

- `tests/fixtures/sample_tariffs.json` — 50 rows hand-curated.
- `tests/fixtures/golden_queries.json` — 20 query→expected-top-1 pairs (the "small manual benchmark" called out in §7 of the spec).
- Embeddings replaced with deterministic hash-based stub in unit tests; real embedder only in nightly integration test.

### 7.4 Evaluation Harness (`scripts/eval.py`)

- Runs golden_queries → reports Top-1 accuracy, Top-5 coverage, mean confidence.
- Output written to `evaluation/run_<date>.json` so improvements are traceable.

### 7.5 Frontend Testing

- Vitest + RTL: SearchBar (validation), ResultCard (label badge color, score formatting), ScoreBreakdown (bar widths).
- One Playwright test: `home → search "wireless earbuds" → assert ≥1 card with label`.

### 7.6 Continuous Quality

- `pre-commit`: ruff, black, eslint, vitest --run, pytest -q.
- GitHub Actions (single workflow): lint → unit → API tests → build frontend.

---

## 8. Project Layout

```
tsunami-tariff-app/
├── plan.md
├── specification.md
├── README.md
├── docker-compose.yml
├── api/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py              # FastAPI entry
│   │   ├── routes/search.py
│   │   ├── routes/explain.py
│   │   ├── services/parser.py
│   │   ├── services/anchor.py
│   │   ├── services/retrieval.py
│   │   ├── services/scorer.py
│   │   ├── services/label.py
│   │   ├── services/explainer.py
│   │   └── data/{db.py, chroma.py, ingest.py}
│   └── tests/
├── web/
│   ├── package.json
│   ├── app/...
│   └── tests/
├── data/
│   ├── raw/                     # downloaded source files
│   ├── processed/               # SQLite + Chroma persistent dirs
│   └── manifest.json
├── scripts/
│   ├── ingest.py                # one-shot ETL
│   └── eval.py                  # benchmark runner
└── .github/workflows/ci.yml
```

---

## 9. One-Week Schedule

| Day | Deliverable |
|-----|-------------|
| **Day 1** | Repo bootstrap, Docker, FastAPI hello, Next.js hello, schema defined, fixtures created, parser+anchor TDD complete. |
| **Day 2** | ETL script + ingestion of CN & ID datasets; SQLite + Chroma populated; manifest emitted. |
| **Day 3** | Scorer + label TDD; retrieval engine integrated; `/api/search` returns deterministic results (no LLM). |
| **Day 4** | LLM explainer; `/api/explain` endpoint; query cache; error model finalized. |
| **Day 5** | Frontend: SearchBar, ResultCard, ScoreBreakdown, ExplanationPanel; loading/empty states. |
| **Day 6** | Eval harness + golden set; tune scoring weights; Playwright smoke; polish UI; disclaimer banner. |
| **Day 7** | Documentation (`README`, `development_log.md`), demo script, final QA, deploy to Render/Fly. |

---

## 10. Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Source data parsing slow / messy | Pre-clean smaller curated subset (~5 chapters) for demo; full ingest is stretch goal. |
| LLM cost / latency | Cache aggressively; explanations are optional (deterministic results render without them). |
| Embedding model availability | Fallback to local `MiniLM` already wired in. |
| Score weights feel arbitrary | Eval harness + golden set let us tune within Day 6. |
| Compliance perception | Persistent disclaimer banner + "Decision support" framing in every response. |

---

## 11. Out of Scope (v1)

- User accounts / saved searches.
- Live tariff updates / scraping.
- FTA-specific rate calculation beyond MFN.
- Multi-target country comparison (CN ↔ third country).
- Bulk CSV upload (post-demo enhancement).

---

## 12. Definition of Done (Demo)

- Search by description / HS6 / CN10 / ID8 returns top-5 in < 2s on cached path, < 5s cold.
- Each result has score breakdown, label, explanation, and at least one source citation.
- Golden-set Top-1 accuracy ≥ 60%, Top-5 coverage ≥ 85%.
- `pytest`, `vitest`, and Playwright all green in CI.
- Disclaimer present on every page and every API response.
