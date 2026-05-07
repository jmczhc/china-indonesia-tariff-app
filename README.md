# China ↔ Indonesia Tariff Mapper

Web app that maps product descriptions, HS codes, or local tariff codes between **China (10-digit)** and **Indonesia (8-digit BTKI)**, returning the **Top-5 most likely matches** with confidence scores, explanations, and source references.

> ⚠️ **DATA SCOPE — READ BEFORE USE**
> The bundled corpus is ingested from real, public sources:
> - **China GACC 2024 commodity-code master**
>   (`2024最新商品编码和申报要素（2024.01.01）.xlsx`, effective 2024-01-01) —
>   real **CN10 codes** for chapters 1–4 (706 rows), Chinese descriptions,
>   real MFN / general / VAT / consumption-tax rates, plus the official
>   **customs declaration elements (申报要素)** that must be filled when
>   importing into China.
> - **WITS Country-TariffData 2022** (CHN & IDN reporters) — canonical English
>   HS6 descriptions + real bilateral applied rates (CN ↔ ID under ACFTA).
> - **Indonesia BTKI 2022 chapters 1, 2, 4** (DGCE PDFs, OCR-extracted) —
>   real 8-digit ID codes (130 of our rows).
> - **WCO HS 2022 nomenclature** — English HS6 descriptions for chapter 4.
>
> Coverage: **HS chapters 01–04** (live animals, meat, fish, dairy & eggs).
> Limitations:
> - For HS6 codes outside the BTKI OCR's recovery, ID rows fall back to HS6.
> - Bilateral applied rates come from WITS 2022 (CN MFN/VAT come from GACC
>   2024). Always confirm against <http://www.customs.gov.cn/> and
>   <https://insw.go.id/>.
>
> Decision support only — not a binding customs classification.

---

## Quick Start

```bash
# 1. install
pip install -r api/requirements.txt

# 2. run server (frontend included)
cd api && python -m uvicorn app.main:app --reload

# 3. open
http://localhost:8000
```

That's it. No database setup, no API keys, no build chain.

---

## What it does

Type any of these and pick a target country:

| Input | Example (within current corpus, chapters 01–04) |
|-------|--------------------------------------------------|
| Free-text description | `frozen shark fins`, `atlantic salmon`, `yogurt fermented milk` |
| 6-digit HS code | `030392` (shark fins), `040320` (yogurt) |
| China 10-digit | `0303920010` (frozen endangered shark fins) |
| Indonesia 8-digit | `04032019` (yogurt subdivision) |

You get up to 5 ranked candidates, each with:
- target-country code + tariff rate
- 4-component score breakdown (HS prefix · semantic · structure · heuristic)
- match label (Exact / Likely / Partial / Manual Review Required)
- explanation, divergence note, source citation

---

## Project Layout

```
.
├── api/                    FastAPI backend
│   ├── app/
│   │   ├── main.py         routes + factory
│   │   └── services/       parser, anchor, embedder, retrieval,
│   │                       scorer, label, explainer, pipeline
│   └── tests/              pytest (81 tests)
│       └── fixtures/       sample_tariffs.json, golden_queries.json
├── web/                    vanilla HTML/CSS/JS UI
├── scripts/
│   ├── ingest.py           merge all sources → runtime corpus
│   ├── parse_cn_2024.py    parse GACC 2024 xlsx → CN10 + declaration elements
│   ├── parse_cn_master.py  fallback parser for the master tariff PDF
│   ├── cn_translations.py  Chinese → English declaration-element names
│   └── eval.py             golden-set benchmark
├── specification.md        product spec
├── plan.md                 system design
├── build_documentation.md  tools, prompts, methodology, reflection
└── development_log.md      decisions, deviations, iterations
```

---

## Data

- **Sources** (all public, real, ingested via `scripts/ingest.py`):

  | File at repo root | What it provides |
  |-------------------|------------------|
  | `2024最新商品编码和申报要素（2024.01.01）.xlsx` | China GACC 2024 commodity-code master (effective 2024-01-01) — **real CN10 codes**, MFN / general / VAT / consumption-tax rates, declaration elements (申报要素), Chinese descriptions |
  | `WITS-CHN_2022_tariffdata.xlsx` | China HS6 + bilateral applied rate vs. ID, English descriptions (2022) |
  | `WITS-IDN_2022_tariffdata.xlsx` | Indonesia HS6 + MFN + bilateral applied rate vs. CN, English descriptions (2022) |
  | `*-chapter-1-(converted).pdf` `*-chapter-2-(converted).pdf` `*-chapter-4-(converted).pdf` | Indonesia BTKI 2022 chapters 1, 2, 4 — real ID8 codes (Tesseract OCR) |
  | `p6-103.pdf` | China Customs Import Tariff master schedule (text PDF, chapters 1–4) — kept as a backup CN source via `scripts/parse_cn_master.py` |

- **Resulting corpus** (724 rows):
  - **456 CN rows, all with real CN10 codes** from the GACC 2024 master, with MFN, VAT, general rates, and **declaration elements** for each.
  - 268 ID rows (130 with real ID8 from BTKI OCR; rest at HS6)
  - HS chapters: **01, 02, 03, 04** (live animals, meat, fish, dairy & eggs)
- **Why ID has 130 real ID8 codes (not full BTKI coverage)**: the BTKI PDFs
  are image scans, so codes are extracted via Tesseract OCR. We OCR each
  page at 300 + 500 DPI across multiple PSM modes and the eng + ind language
  packs; this recovers ~130 of an estimated ~250–300 codes. Uncovered HS6
  codes fall back to HS6.

- **Source files are gitignored** (`*.xlsx`, `*.pdf`). Clone the repo and
  drop them in at the repo root yourself if you want to re-run ingestion.
  The runtime corpus (`api/tests/fixtures/sample_tariffs.json`) ships
  pre-built, so the app + tests work immediately without the raw sources.
- **Re-ingest pipeline** (after dropping the source files in):
  ```bash
  # one-time: render BTKI image PDFs at 300+500 DPI
  mkdir -p /tmp/btki_ocr
  pdftoppm -r 300 d4ffeb744*.pdf /tmp/btki_ocr/ch1     -png
  pdftoppm -r 300 211e2e72*.pdf  /tmp/btki_ocr/ch2     -png
  pdftoppm -r 300 29f219ed*.pdf  /tmp/btki_ocr/ch4     -png
  pdftoppm -r 500 d4ffeb744*.pdf /tmp/btki_ocr/ch1_hi  -png
  pdftoppm -r 500 211e2e72*.pdf  /tmp/btki_ocr/ch2_hi  -png
  pdftoppm -r 500 29f219ed*.pdf  /tmp/btki_ocr/ch4_hi  -png

  # parse + merge
  python scripts/parse_cn_2024.py   # GACC xlsx  → cn_2024_chapters_1_to_4.json
  python scripts/ingest.py          # merge all  → sample_tariffs.json + manifest.json
  ```

---

## How matching works

```
parse → resolve HS6 anchor → retrieve (HS prefix ∪ TF-cosine) → score → label → explain
```

**Score (0–100)** = HS prefix (0–40) + semantic (0–30) + structure (0–20) + heuristic (0–10).
**Manual Review Required** when total < 40, no anchor, or signals conflict (per spec §3.7).

---

## API

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/search` | Top-5 match for `{query, target_country, top_k}` |
| `GET` | `/api/explain/{code}?country=CN\|ID` | Source row + citation |
| `GET` | `/api/health` | Manifest (row counts, ingest date) |

OpenAPI docs auto-generated at `/docs`.

---

## Tests & Eval

```bash
cd api && python -m pytest         # 81 unit + integration tests
python scripts/eval.py --verbose   # golden-set benchmark
```

Current results on the bundled golden set (n=24):

| Metric | Value | Target (DoD) |
|--------|-------|--------------|
| Top-1 accuracy | **87.5%** | ≥ 60% |
| Top-5 coverage | **95.8%** | ≥ 85% |
| Mean top-1 confidence | 87.3 / 100 | — |

The 24-query golden set exercises the real CN10 capelin code, real ID8
dairy/yogurt codes, and chapter-4 dairy descriptions. Misses reflect real
TF-cosine failure modes: keyword-stuffed queries dilute the discriminating
token (e.g. *"horse meat fresh chilled frozen"* picks goat-meat 020450
because every sibling meat row contains the *fresh, chilled or frozen*
phrase verbatim — only adding *horse* alone correctly anchors 020500).

---

## Stack

Python 3.11+ · FastAPI · pytest · vanilla HTML/CSS/JS · TF-cosine in-process retrieval (offline, no ML deps).

The embedder and explainer are single seams — swap to `sentence-transformers` and `gpt-4o-mini` without touching the pipeline.

---

## License & Compliance

Tariff data is ingested from real public sources (GACC 2024 commodity-code
master, World Bank WITS 2022, Indonesia BTKI 2022). It still must be
verified against the current official schedules at
<http://www.customs.gov.cn/> and <https://insw.go.id/> before any
operational use — rates change, and the OCR layer for the Indonesian
side recovers ~50% of the 8-digit codes. This tool is decision support,
not legal advice or a binding customs classification.
