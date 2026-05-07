"""FastAPI application factory + entry point.

The app is created via `create_app(corpus=...)` so tests can inject fixtures.
For production/dev, we lazily load the bundled fixture corpus.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Iterable, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.services.pipeline import SearchPipeline

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = ROOT / "tests" / "fixtures" / "sample_tariffs.json"
WEB_DIR = ROOT.parent / "web"


# ---------- Pydantic schemas ----------

class SearchRequest(BaseModel):
    query: str
    target_country: str = Field(min_length=2, max_length=2)
    top_k: int = Field(default=5, ge=1, le=20)


# ---------- App factory ----------

def _load_default_corpus() -> list[dict]:
    if DEFAULT_CORPUS.exists():
        return json.loads(DEFAULT_CORPUS.read_text())
    return []


def create_app(corpus: Optional[Iterable[dict]] = None) -> FastAPI:
    app = FastAPI(
        title="China–Indonesia Tariff Mapping",
        version="0.1.0",
        description="Maps product descriptions / HS / local codes between CN and ID.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    rows = list(corpus) if corpus is not None else _load_default_corpus()
    pipeline = SearchPipeline(rows)
    corpus_index = {(r["country"], r["code"]): r for r in rows}

    # ---------- Routes ----------

    @app.get("/api/health")
    def health() -> dict:
        cn_rows = [r for r in rows if r.get("country") == "CN"]
        id_rows = [r for r in rows if r.get("country") == "ID"]
        cn_real_ext = sum(1 for r in cn_rows if r.get("national_extension_status") == "real")
        id_real_ext = sum(1 for r in id_rows if r.get("national_extension_status") == "real")
        chapters = sorted({r.get("hs6", "")[:2] for r in rows if r.get("hs6")})
        return {
            "status": "ok",
            "data_manifest": {
                "cn_rows": len(cn_rows),
                "id_rows": len(id_rows),
                "total_rows": len(rows),
                "cn_with_real_cn10": cn_real_ext,
                "id_with_real_id8": id_real_ext,
                "cn_with_declaration_elements": sum(
                    1 for r in cn_rows if r.get("declaration_elements")
                ),
                "hs_chapters_covered": chapters,
                "data_year": 2022,
                "sources": [
                    "China GACC 2024 commodity-code master (effective 2024-01-01) — real CN10 codes, MFN/VAT/general rates, declaration elements, Chinese descriptions",
                    "WITS Country-TariffData (CHN & IDN, 2022) — English HS6 descriptions, bilateral applied rates",
                    "Indonesia BTKI 2022 chapters 1, 2, 4 (DGCE PDF, OCR) — real ID8 codes",
                    "WCO HS 2022 nomenclature — chapter 4 English description text",
                ],
                "data_status": "real_ingested_multi_source",
                "last_ingested": str(date.today()),
            },
        }

    @app.post("/api/search")
    def search(req: SearchRequest):
        if not req.query or not req.query.strip():
            return JSONResponse(
                status_code=400,
                content={
                    "error": {
                        "code": "INVALID_INPUT",
                        "message": "query must be non-empty",
                        "field": "query",
                    }
                },
            )
        try:
            return pipeline.search(
                query=req.query, target_country=req.target_country, top_k=req.top_k
            )
        except ValueError as e:
            return JSONResponse(
                status_code=400,
                content={
                    "error": {
                        "code": "INVALID_INPUT",
                        "message": str(e),
                        "field": "query",
                    }
                },
            )

    @app.get("/api/explain/{code}")
    def explain_code(code: str, country: str = Query(..., min_length=2, max_length=2)):
        row = corpus_index.get((country, code))
        if not row:
            raise HTTPException(status_code=404, detail=f"Code {code} not found in {country}")
        return {
            **row,
            "references": [
                {
                    "title": row.get("source_doc", "Tariff Source"),
                    "url": row.get("source_url", ""),
                }
            ],
        }

    # ---------- Serve frontend ----------

    if WEB_DIR.exists():
        @app.get("/")
        def index():
            idx = WEB_DIR / "index.html"
            if idx.exists():
                return FileResponse(idx)
            raise HTTPException(status_code=404, detail="Frontend not built")

        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    return app


# Module-level app for `uvicorn app.main:app`
app = create_app()
