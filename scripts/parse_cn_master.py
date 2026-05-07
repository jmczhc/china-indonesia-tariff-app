"""Parser for the China master import tariff PDF (`p6-103.pdf`, chapters 1-4).

Produces one record per CN8 tariff line with:
  cn8, hs6, description_zh, mfn_rate, general_rate

Output: data/processed/cn_master_chapters_1_to_4.json
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "p6-103.pdf"
OUT = ROOT / "data" / "processed" / "cn_master_chapters_1_to_4.json"

ZH_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8}

CODE_RE = re.compile(r"^\d{4}\.\d{4}$")
NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")


def find_chapter_pages(pdf) -> dict[int, int]:
    """Locate the first page of each chapter by content (not TOC)."""
    starts: dict[int, int] = {}
    for i, page in enumerate(pdf.pages):
        text = page.extract_text() or ""
        lines = [ln.strip() for ln in text.splitlines()]
        for li, line in enumerate(lines):
            if line.startswith("第") and line.endswith("章") and len(line) <= 5:
                zh = line[1:-1]
                if zh not in ZH_NUM:
                    continue
                ch = ZH_NUM[zh]
                # require a real chapter page: must be followed by 注释/注: within 2 lines
                tail = " ".join(lines[li + 1: li + 4])
                if ("注释" in tail or "注：" in tail) and ch not in starts:
                    starts[ch] = i
    return starts


def parse_table_row(row: list[str | None]) -> dict | None:
    if not row or len(row) < 4:
        return None
    code_cell = (row[1] or "").strip()
    if not CODE_RE.match(code_cell):
        return None
    cn8 = code_cell.replace(".", "")
    desc = (row[2] or "").strip()
    # strip leading dashes that mark hierarchy
    desc = desc.lstrip("- ").strip() or None
    mfn_cell = (row[3] or "").strip()
    mfn_match = NUM_RE.match(mfn_cell)
    mfn = float(mfn_match.group(1)) if mfn_match else None
    # general rate: rightmost column with a leading number
    general = None
    for cell in reversed(row):
        if cell:
            m = NUM_RE.match(cell.strip())
            if m:
                general = float(m.group(1))
                break
    return {"cn8": cn8, "hs6": cn8[:6], "description_zh": desc, "mfn_rate": mfn, "general_rate": general}


def main() -> None:
    if not PDF.exists():
        raise SystemExit(f"missing {PDF}")
    with pdfplumber.open(PDF) as pdf:
        chapters = find_chapter_pages(pdf)
        rows: list[dict] = []
        sorted_chs = sorted(chapters.items())
        for k, (ch, start) in enumerate(sorted_chs):
            end = sorted_chs[k + 1][1] if k + 1 < len(sorted_chs) else len(pdf.pages)
            for pi in range(start, end):
                page = pdf.pages[pi]
                for table in page.extract_tables() or []:
                    for raw in table:
                        rec = parse_table_row(raw)
                        if rec and rec["cn8"].startswith(f"{ch:02d}"):
                            rows.append(rec)
    # dedupe on cn8 (rates inside table can repeat across page-bottom continuations)
    seen: dict[str, dict] = {}
    for r in rows:
        if r["cn8"] not in seen:
            seen[r["cn8"]] = r
    out = sorted(seen.values(), key=lambda r: r["cn8"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2))

    by_chap: dict[str, int] = {}
    for r in out:
        by_chap[r["cn8"][:2]] = by_chap.get(r["cn8"][:2], 0) + 1
    print(f"Parsed {len(out)} unique CN8 rows from {PDF.name}")
    for ch, n in sorted(by_chap.items()):
        print(f"  Chapter {ch}: {n} rows")
    print(f"  → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
