"""Parser for the 2024 official China customs commodity codes xlsx.

File: 2024最新商品编码和申报要素（2024.01.01）.xlsx
Source: GACC-published commodity-code master, effective 2024-01-01.

Sheet 1 (商品编码明细): one row per CN10 with rates, descriptions, units.
Sheet 3 (海关申报要素): N rows per CN10, listing the declaration elements
   that must be filled out at customs (品牌类型, 用途, 品种, GTIN, ...).

Output: data/processed/cn_2024_chapters_1_to_4.json — list of
{cn10, cn8, hs6, description_zh, mfn_rate, general_rate, vat_rate,
 provisional_rate, unit, declaration_elements: [{seq, name, required, options}]}

Restricted to chapters 01-04 (the corpus's current scope) to keep the file
small; widen by editing CHAPTER_FILTER below.
"""
from __future__ import annotations

import json
import re
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
XLSX = ROOT / "2024最新商品编码和申报要素（2024.01.01）.xlsx"
OUT = ROOT / "data" / "processed" / "cn_2024_chapters_1_to_4.json"

CHAPTER_FILTER = {"01", "02", "03", "04"}

_PCT_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*%?")


def _pct(v) -> float | None:
    """Parse '15%' or '15' or '0' to float; None on empty/non-numeric."""
    if v is None:
        return None
    s = str(v).strip()
    if not s or s in ("-", "无"):
        return None
    m = _PCT_RE.match(s)
    return float(m.group(1)) if m else None


def _parse_master_sheet(ws) -> dict[str, dict]:
    """Sheet 1: one row per CN10."""
    out: dict[str, dict] = {}
    headers: list[str] = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0:
            headers = [str(c).strip() if c else "" for c in row]
            continue
        if not row or not row[2]:
            continue
        cn10 = str(row[2]).strip().zfill(10)
        if cn10[:2] not in CHAPTER_FILTER:
            continue
        cn8 = str(row[0]).strip().zfill(8) if row[0] else cn10[:8]
        rec = {
            "cn10": cn10,
            "cn8": cn8,
            "hs6": cn10[:6],
            "description_zh": str(row[3]).strip() if row[3] else None,
            "mfn_rate": _pct(row[4]),
            "general_rate": _pct(row[5]),
            "provisional_rate": _pct(row[6]),
            "consumption_tax_rate": _pct(row[7]),
            "vat_rate": _pct(row[8]),
            "export_rate": _pct(row[9]),
            "export_provisional_rate": _pct(row[10]),
            "unit_code": str(row[11]).strip() if len(row) > 11 and row[11] else None,
        }
        out[cn10] = rec
    return out


def _parse_elements_sheet(ws) -> dict[str, list[dict]]:
    """Sheet 3: N rows per CN10 — declaration elements."""
    out: dict[str, list[dict]] = {}
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0 or not row or not row[0]:
            continue
        cn10 = str(row[0]).strip().zfill(10)
        if cn10[:2] not in CHAPTER_FILTER:
            continue
        seq = row[2]
        name = str(row[3]).strip() if row[3] else None
        required = str(row[4]).strip() if row[4] else None
        options_codes = str(row[6]).strip() if row[6] else None
        options_text = str(row[7]).strip() if row[7] else None
        if not name:
            continue
        elem = {
            "seq": int(seq) if isinstance(seq, (int, float)) else seq,
            "name": name,
            "required": required == "非空",
        }
        if options_text:
            # store the human-readable option text (often pipe-separated)
            elem["options_hint"] = options_text[:200]
        out.setdefault(cn10, []).append(elem)
    # sort each list by seq
    for cn10 in out:
        out[cn10].sort(key=lambda e: e.get("seq") or 0)
    return out


def main() -> None:
    if not XLSX.exists():
        raise SystemExit(f"missing {XLSX}")
    wb = openpyxl.load_workbook(XLSX, data_only=True, read_only=True)
    master = _parse_master_sheet(wb["2024商品编码明细"])
    elements = _parse_elements_sheet(wb["2024最新海关申报要素"])

    # join
    rows = []
    for cn10, rec in sorted(master.items()):
        rec["declaration_elements"] = elements.get(cn10, [])
        rows.append(rec)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2))

    by_chap: dict[str, int] = {}
    with_elems = 0
    for r in rows:
        by_chap[r["cn10"][:2]] = by_chap.get(r["cn10"][:2], 0) + 1
        if r["declaration_elements"]:
            with_elems += 1
    print(f"Parsed {len(rows)} CN10 rows from {XLSX.name}")
    for ch, n in sorted(by_chap.items()):
        print(f"  Chapter {ch}: {n}")
    print(f"  with declaration elements: {with_elems}/{len(rows)}")
    print(f"  → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
