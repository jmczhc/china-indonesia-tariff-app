"""Evaluation harness for the tariff mapping pipeline.

Runs the curated golden query set and reports:
- Top-1 accuracy on expected HS6
- Top-5 coverage on expected HS6
- Mean confidence of top-1
- Per-query results (verbose)

Usage:
  python scripts/eval.py             # summary
  python scripts/eval.py --verbose   # per-query breakdown
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.services.pipeline import SearchPipeline  # noqa: E402

CORPUS = ROOT / "api" / "tests" / "fixtures" / "sample_tariffs.json"
GOLDEN = ROOT / "api" / "tests" / "fixtures" / "golden_queries.json"
OUT_DIR = ROOT / "evaluation"


def load(p: Path) -> list[dict]:
    return json.loads(p.read_text())


def run(verbose: bool = False) -> dict:
    corpus = load(CORPUS)
    golden = load(GOLDEN)
    pipeline = SearchPipeline(corpus)

    top1_hits = 0
    top5_hits = 0
    confidences = []
    rows = []

    for q in golden:
        out = pipeline.search(query=q["query"], target_country=q["target_country"], top_k=5)
        results = out["results"]
        top_codes = [r.get("hs6") for r in results]

        top1 = bool(results) and results[0].get("hs6") == q["expected_hs6"]
        top5 = q["expected_hs6"] in top_codes

        top1_hits += int(top1)
        top5_hits += int(top5)
        if results:
            confidences.append(results[0]["score"]["total"])

        rows.append(
            {
                "query": q["query"],
                "target_country": q["target_country"],
                "expected_hs6": q["expected_hs6"],
                "top1_hs6": top_codes[0] if top_codes else None,
                "top5_hs6": top_codes,
                "top1_confidence": results[0]["score"]["total"] if results else None,
                "top1_label": results[0]["label"] if results else None,
                "top1_correct": top1,
                "top5_correct": top5,
            }
        )

    n = len(golden)
    summary = {
        "n": n,
        "top1_accuracy": round(top1_hits / n, 3) if n else 0,
        "top5_coverage": round(top5_hits / n, 3) if n else 0,
        "mean_top1_confidence": round(sum(confidences) / len(confidences), 2) if confidences else 0,
        "timestamp": datetime.now(timezone.utc).isoformat() + "Z",
    }

    OUT_DIR.mkdir(exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    out_path = OUT_DIR / f"run_{ts}.json"
    out_path.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))

    print(f"Eval over {n} queries")
    print(f"  Top-1 accuracy : {summary['top1_accuracy']:.1%}")
    print(f"  Top-5 coverage : {summary['top5_coverage']:.1%}")
    print(f"  Mean top-1 conf: {summary['mean_top1_confidence']}/100")
    print(f"  Report written : {out_path.relative_to(ROOT)}")

    if verbose:
        print("\nPer-query:")
        for r in rows:
            mark = "✓" if r["top1_correct"] else ("∼" if r["top5_correct"] else "✗")
            print(
                f"  {mark} '{r['query']}' → expected {r['expected_hs6']} "
                f"got {r['top1_hs6']} ({r['top1_label']}, {r['top1_confidence']})"
            )

    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", "-v", action="store_true")
    args = ap.parse_args()
    s = run(verbose=args.verbose)
    # Exit non-zero if Top-1 accuracy below the DoD threshold (60%)
    sys.exit(0 if s["top1_accuracy"] >= 0.60 else 1)
