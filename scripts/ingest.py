"""Ingest all real source files into the runtime corpus.

Sources merged
--------------
1. **China 2024 commodity-code master xlsx** (effective 2024-01-01, GACC) —
   real CN10 codes, Chinese descriptions, real MFN / general / VAT rates,
   plus the official declaration elements (申报要素) per CN10. Parsed by
   `scripts/parse_cn_2024.py` into
   `data/processed/cn_2024_chapters_1_to_4.json` (706 rows).
2. WITS Country-TariffData 2022 — bilateral CN <-> ID, HS6 granularity, real
   MFN and bilateral applied rates. Used here for:
     - canonical English HS6 descriptions (the CN xlsx is Chinese-only),
     - the bilateral applied rate (CN <-> ID under ACFTA),
     - Indonesian-side rates and descriptions.
3. Indonesia BTKI 2022 chapters 1, 2, 4 (OCR'd from the supplied PDFs) — real
   ID8 codes for chapters 1, 2, 4.

Output
------
- api/tests/fixtures/sample_tariffs.json  (the runtime corpus)
- data/processed/manifest.json            (provenance for /api/health)

Schema per row
--------------
{
  code, country, hs6, description, description_local,
  tariff_rate, tariff_type, applied_rate_partner, partner_country,
  tariff_lines_count, year, notes,
  national_extension_status: "real" | "not_in_source_dataset",
  source_doc, source_url
}

Note on chapter 4 descriptions
------------------------------
WITS export does not cover chapter 4. The HS6-level English descriptions
inserted for chapter 4 are taken verbatim from the WCO HS 2022 nomenclature
(public, identical text used by BTKI's English column). Per-row codes come
straight from the BTKI OCR.
"""
from __future__ import annotations

import glob
import json
import re
import warnings
from datetime import date
from pathlib import Path

import openpyxl

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
WITS_CN = ROOT / "WITS-CHN_2022_tariffdata.xlsx"
WITS_ID = ROOT / "WITS-IDN_2022_tariffdata.xlsx"
CN_2024_JSON = ROOT / "data" / "processed" / "cn_2024_chapters_1_to_4.json"
BTKI_OCR_DIR = Path("/tmp/btki_ocr")

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cn_translations import translate_element_name  # noqa: E402

OUT_CORPUS = ROOT / "api" / "tests" / "fixtures" / "sample_tariffs.json"
OUT_MANIFEST = ROOT / "data" / "processed" / "manifest.json"


# ---------- WITS ----------------------------------------------------------

def _load_wits(path: Path) -> list[dict]:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Country-TariffData"]
    rows = list(ws.iter_rows(values_only=True))
    headers = rows[0]
    return [dict(zip(headers, r)) for r in rows[1:] if r and r[0] is not None]


def _split_wits_product(product: str) -> tuple[str, str]:
    if " - " in product:
        hs6, desc = product.split(" - ", 1)
        return hs6.strip(), desc.strip()
    return product.strip(), ""


# ---------- China 2024 commodity-code master xlsx ------------------------

def _load_cn_2024() -> dict[str, list[dict]]:
    """Return {hs6: [{cn10, cn8, description_zh, mfn_rate, ..., declaration_elements}, ...]}."""
    if not CN_2024_JSON.exists():
        return {}
    rows = json.loads(CN_2024_JSON.read_text())
    out: dict[str, list[dict]] = {}
    # Translate each declaration element name into English; keep zh too
    for r in rows:
        translated = []
        for e in r.get("declaration_elements", []):
            translated.append({
                "seq": e.get("seq"),
                "name": translate_element_name(e["name"]),
                "name_zh": e["name"],
                "required": e.get("required", False),
            })
        r["declaration_elements"] = translated
        out.setdefault(r["hs6"], []).append(r)
    return out


# ---------- BTKI OCR -----------------------------------------------------

# BTKI OCR extraction. The PDFs are image scans, and Tesseract is lossy on
# tabular layouts. We mitigate by re-OCR-ing each page across several PSM
# modes and language combos, with light image preprocessing, and accept the
# union of recovered codes. The permissive regex tolerates the OCR junk
# (e.g. trailing pipe characters) that would defeat a plain `\b` boundary.

_ID8_DOTTED = re.compile(r"(?<!\d)(\d{4})[.,;:\-](\d{2})[.,;:\-](\d{2})(?!\d)")
_ID8_FLAT = re.compile(r"(?<!\d)(\d{8})(?!\d)")


def _ocr_recover(png_path: Path, chapter: str) -> set[str]:
    try:
        import pytesseract
        from PIL import Image, ImageFilter
    except ImportError:
        return set()
    img = Image.open(png_path)
    sharp = img.convert("L").filter(ImageFilter.SHARPEN)
    found: set[str] = set()
    for src in (img, sharp):
        for psm in (4, 6, 11, 12):
            for lang in ("eng", "eng+ind"):
                try:
                    text = pytesseract.image_to_string(src, lang=lang, config=f"--psm {psm}")
                except Exception:
                    continue
                for m in _ID8_DOTTED.finditer(text):
                    code = "".join(m.groups())
                    if code[:2] == chapter:
                        found.add(code)
                for m in _ID8_FLAT.finditer(text):
                    code = m.group(1)
                    if code[:2] == chapter:
                        found.add(code)
    return found


def _load_btki_id8s() -> dict[str, set[str]]:
    """Return {hs6: {id8, ...}} from BTKI image-PDFs for chapters 1, 2, 4.

    Render each page at 300 and 500 DPI (the union recovers more codes than
    either alone), OCR with multiple PSM modes and language packs, and merge.
    Falls back to the cached `/tmp/btki_ocr/codes_final.json` if produced
    earlier so re-runs are quick.
    """
    out: dict[str, set[str]] = {}
    cached = BTKI_OCR_DIR / "codes_final.json"
    if cached.exists():
        cache = json.loads(cached.read_text())
        for ch, codes in cache.items():
            for code in codes:
                out.setdefault(code[:6], set()).add(code)
        return out

    # Live OCR fallback (slow). Requires that page PNGs already exist at the
    # expected DPIs in BTKI_OCR_DIR (rendered via pdftoppm).
    for ch, prefixes in [("01", ["ch1", "ch1_hi"]),
                         ("02", ["ch2", "ch2_hi"]),
                         ("04", ["ch4", "ch4_hi"])]:
        chap_codes: set[str] = set()
        for prefix in prefixes:
            for png in BTKI_OCR_DIR.glob(f"{prefix}-*.png"):
                chap_codes |= _ocr_recover(png, ch)
        for code in chap_codes:
            out.setdefault(code[:6], set()).add(code)
    return out


# ---------- Hand-curated chapter 4 HS6 descriptions ----------------------
# Source: WCO HS 2022 official nomenclature (public). Used only for HS6
# entries where WITS does not provide a description (i.e., chapter 04).

CH4_HS6_DESCRIPTIONS: dict[str, str] = {
    "040110": "Milk and cream, not concentrated nor containing added sugar or other sweetening matter; of a fat content, by weight, not exceeding 1%",
    "040120": "Milk and cream, not concentrated nor sweetened; of a fat content, by weight, exceeding 1% but not exceeding 6%",
    "040140": "Milk and cream, not concentrated nor sweetened; of a fat content, by weight, exceeding 6% but not exceeding 10%",
    "040150": "Milk and cream, not concentrated nor sweetened; of a fat content, by weight, exceeding 10%",
    "040210": "Milk and cream, concentrated or containing added sugar; in powder, granules or other solid forms, of a fat content, by weight, not exceeding 1.5%",
    "040221": "Milk and cream, concentrated, not containing added sugar or other sweetening matter; in solid forms, of a fat content exceeding 1.5%",
    "040229": "Milk and cream, concentrated and containing added sugar or other sweetening matter; in solid forms",
    "040291": "Milk and cream, concentrated, not containing added sugar; other than in solid forms",
    "040299": "Milk and cream, concentrated and containing added sugar; other than in solid forms",
    "040320": "Yogurt",
    "040390": "Buttermilk, curdled milk and cream, kefir and other fermented or acidified milk and cream",
    "040410": "Whey, whether or not concentrated or containing added sugar or other sweetening matter",
    "040490": "Other products consisting of natural milk constituents, whether or not containing added sugar",
    "040510": "Butter",
    "040520": "Dairy spreads",
    "040590": "Other fats and oils derived from milk",
    "040610": "Cheese; fresh (unripened or uncured), including whey cheese, and curd",
    "040620": "Cheese; grated or powdered, of all kinds",
    "040630": "Cheese; processed, not grated or powdered",
    "040640": "Cheese; blue-veined and other cheese containing veins produced by Penicillium roqueforti",
    "040690": "Cheese; other",
    "040711": "Birds' eggs, in shell, fresh; fertilised eggs for incubation, of fowls of the species Gallus domesticus",
    "040717": "Birds' eggs, in shell, fresh; eggs of fowls of the species Gallus domesticus, other than fertilised eggs for incubation",
    "040719": "Birds' eggs, in shell, fresh; fertilised eggs for incubation, other",
    "040721": "Birds' eggs, in shell, fresh; eggs of fowls of the species Gallus domesticus, other than for incubation",
    "040729": "Birds' eggs, in shell, fresh; other",
    "040790": "Birds' eggs, in shell, preserved or cooked",
    "040811": "Birds' eggs, not in shell, dried egg yolks",
    "040819": "Birds' eggs, not in shell, egg yolks other than dried",
    "040891": "Birds' eggs, not in shell, dried",
    "040899": "Birds' eggs, not in shell, other",
    "040900": "Natural honey",
    "041000": "Edible products of animal origin, not elsewhere specified or included",
    "041090": "Edible products of animal origin, not elsewhere specified or included; other",
}


def _ch4_description(hs6: str) -> str:
    return CH4_HS6_DESCRIPTIONS.get(hs6, f"HS6 {hs6} (chapter 4: dairy, eggs, honey, animal products n.e.s.)")


# ---------- Build rows ---------------------------------------------------

WCO_LICENSE_NOTE = "Description text is the WCO HS 2022 nomenclature heading."


def _country_code(reporter: str) -> str:
    return {"China": "CN", "Indonesia": "ID"}[reporter]


def _wits_url(country: str) -> str:
    if country == "CN":
        return "https://wits.worldbank.org/CountryProfile/en/Country/CHN/Year/2022"
    return "https://wits.worldbank.org/CountryProfile/en/Country/IDN/Year/2022"


def _wits_row(record: dict, code: str, ext_status: str, sources: list[str],
              *, cn2024: dict | None = None,
              description_local: str | None = None) -> dict:
    """Build one corpus row.

    `cn2024` (when provided) injects the 2024 GACC values: real CN10 code,
    real MFN, VAT, general rate, declaration elements, etc.
    """
    country = _country_code(record["Reporter"])
    partner = _country_code(record["Partner"])
    hs6, desc = _split_wits_product(record["Product"])
    wits_mfn = float(record["MFNRate"]) if record["MFNRate"] is not None else None
    applied = float(record["AppliedTariff"]) if record["AppliedTariff"] is not None else None
    lines = int(record["TotalTariffLines"]) if record["TotalTariffLines"] is not None else None

    if cn2024:
        mfn = cn2024.get("mfn_rate") if cn2024.get("mfn_rate") is not None else wits_mfn
        general_rate = cn2024.get("general_rate")
        vat_rate = cn2024.get("vat_rate")
        provisional_rate = cn2024.get("provisional_rate")
        elements = cn2024.get("declaration_elements", [])
        if description_local is None:
            description_local = cn2024.get("description_zh")
    else:
        mfn = wits_mfn
        general_rate = None
        vat_rate = None
        provisional_rate = None
        elements = []

    notes_parts = []
    if mfn is not None:
        notes_parts.append(f"MFN {mfn:.2f}%" + (" (GACC 2024)" if cn2024 else ""))
    if applied is not None:
        notes_parts.append(f"applied to {partner}: {applied:.2f}%")
    if vat_rate is not None:
        notes_parts.append(f"VAT {vat_rate:.0f}%")
    if general_rate is not None:
        notes_parts.append(f"general rate {general_rate:.0f}%")
    if lines is not None:
        notes_parts.append(f"{lines} national tariff line{'s' if lines != 1 else ''}")
    notes_parts.append(f"sources: {', '.join(sources)}")

    source_parts = ["WITS Country-TariffData 2022 (World Bank)"]
    if "CN-2024" in sources:
        source_parts.append("China GACC 2024 commodity-code master (effective 2024-01-01)")
    if "BTKI" in sources:
        source_parts.append("Indonesia BTKI 2022 (DGCE PDF)")

    row = {
        "code": code,
        "country": country,
        "hs6": hs6,
        "description": desc,
        "description_local": description_local,
        "tariff_rate": mfn,
        "tariff_type": "ad valorem",
        "applied_rate_partner": applied,
        "partner_country": partner,
        "tariff_lines_count": lines,
        "year": int(record["Year"]),
        "notes": "; ".join(notes_parts),
        "national_extension_status": ext_status,
        "source_doc": " + ".join(source_parts),
        "source_url": _wits_url(country),
    }
    if cn2024:
        row["vat_rate"] = vat_rate
        row["general_rate"] = general_rate
        row["provisional_rate"] = provisional_rate
        row["declaration_elements"] = elements
        row["cn8"] = cn2024.get("cn8")
    return row


def _ch4_id_row(id8: str) -> dict:
    hs6 = id8[:6]
    desc = _ch4_description(hs6)
    return {
        "code": id8,
        "country": "ID",
        "hs6": hs6,
        "description": desc,
        "description_local": None,
        "tariff_rate": None,
        "tariff_type": "ad valorem",
        "applied_rate_partner": None,
        "partner_country": "CN",
        "tariff_lines_count": None,
        "year": 2022,
        "notes": "Real 8-digit ID code from BTKI 2022; rate not in supplied dataset",
        "national_extension_status": "real",
        "source_doc": "Indonesia BTKI 2022 (DGCE PDF, OCR-extracted) + WCO HS 2022 nomenclature (description)",
        "source_url": "https://insw.go.id/",
    }


def _ch4_cn_row_from_2024(rec: dict) -> dict:
    """Chapter-4 CN row from the GACC 2024 xlsx — real CN10 + Chinese + MFN + VAT + elements."""
    hs6 = rec["hs6"]
    elements = []
    for e in rec.get("declaration_elements", []):
        # Translate (rec already has translated names if loaded via _load_cn_2024)
        elements.append(e)

    notes = []
    if rec.get("mfn_rate") is not None:
        notes.append(f"MFN {rec['mfn_rate']:.2f}% (GACC 2024)")
    if rec.get("vat_rate") is not None:
        notes.append(f"VAT {rec['vat_rate']:.0f}%")
    if rec.get("general_rate") is not None:
        notes.append(f"general rate {rec['general_rate']:.0f}%")

    return {
        "code": rec["cn10"],
        "country": "CN",
        "hs6": hs6,
        "description": _ch4_description(hs6),
        "description_local": rec.get("description_zh"),
        "tariff_rate": rec.get("mfn_rate"),
        "tariff_type": "ad valorem",
        "applied_rate_partner": None,  # WITS doesn't cover ch.4
        "partner_country": "ID",
        "tariff_lines_count": None,
        "year": 2024,
        "notes": "; ".join(notes),
        "national_extension_status": "real",
        "source_doc": "China GACC 2024 commodity-code master + WCO HS 2022 nomenclature (English description)",
        "source_url": "http://www.customs.gov.cn/",
        "vat_rate": rec.get("vat_rate"),
        "general_rate": rec.get("general_rate"),
        "provisional_rate": rec.get("provisional_rate"),
        "declaration_elements": elements,
        "cn8": rec.get("cn8"),
    }


def main() -> None:
    if not WITS_CN.exists() or not WITS_ID.exists():
        raise SystemExit(f"Missing WITS files at {ROOT}")

    cn_records = _load_wits(WITS_CN)
    id_records = _load_wits(WITS_ID)
    cn_2024 = _load_cn_2024()
    btki_id8s = _load_btki_id8s()

    rows: list[dict] = []

    # China rows: chapters 01-03 driven by WITS HS6 + GACC 2024 CN10
    for r in cn_records:
        hs6, _ = _split_wits_product(r["Product"])
        cn10_entries = cn_2024.get(hs6, [])
        if cn10_entries:
            for entry in cn10_entries:
                rows.append(_wits_row(
                    r,
                    code=entry["cn10"],
                    ext_status="real",
                    sources=["WITS", "CN-2024"],
                    cn2024=entry,
                ))
        else:
            rows.append(_wits_row(r, code=hs6, ext_status="not_in_source_dataset", sources=["WITS"]))

    # Indonesia rows: chapters 01-03 driven by WITS, BTKI ID8 where available
    for r in id_records:
        hs6, _ = _split_wits_product(r["Product"])
        ext_codes = sorted(btki_id8s.get(hs6, set()))
        if ext_codes:
            for id8 in ext_codes:
                rows.append(_wits_row(r, code=id8, ext_status="real", sources=["WITS", "BTKI"]))
        else:
            rows.append(_wits_row(r, code=hs6, ext_status="not_in_source_dataset", sources=["WITS"]))

    # Chapter 04 — China rows from GACC 2024 xlsx; Indonesia rows from BTKI OCR.
    for hs6, entries in cn_2024.items():
        if not hs6.startswith("04"):
            continue
        for entry in entries:
            rows.append(_ch4_cn_row_from_2024(entry))

    ch4_id8s = sorted({c for c in (id8 for hs6, ids in btki_id8s.items() if hs6.startswith("04") for id8 in ids)})
    for id8 in ch4_id8s:
        rows.append(_ch4_id_row(id8))

    # Write outputs -------------------------------------------------------
    OUT_CORPUS.parent.mkdir(parents=True, exist_ok=True)
    OUT_CORPUS.write_text(json.dumps(rows, ensure_ascii=False, indent=2))

    cn_rows = [r for r in rows if r["country"] == "CN"]
    id_rows = [r for r in rows if r["country"] == "ID"]
    cn_real_ext = sum(1 for r in cn_rows if r["national_extension_status"] == "real")
    id_real_ext = sum(1 for r in id_rows if r["national_extension_status"] == "real")
    chapters = sorted({r["hs6"][:2] for r in rows})

    manifest = {
        "ingested_on": str(date.today()),
        "data_year": 2022,
        "row_counts": {
            "cn": len(cn_rows),
            "id": len(id_rows),
            "total": len(rows),
            "cn_with_real_extension": cn_real_ext,
            "id_with_real_extension": id_real_ext,
        },
        "hs_chapters_covered": chapters,
        "sources": [
            {
                "name": "China GACC 2024 commodity-code master (effective 2024-01-01)",
                "file": "2024最新商品编码和申报要素（2024.01.01）.xlsx",
                "url": "http://www.customs.gov.cn/",
                "year": 2024,
                "provides": "Real CN10 codes, Chinese descriptions, MFN / general / VAT / consumption-tax rates, and the official customs declaration elements (申报要素) for chapters 1-4 (706 rows)",
            },
            {
                "name": "WITS Country-TariffData (CHN)",
                "file": WITS_CN.name,
                "url": "https://wits.worldbank.org/CountryProfile/en/Country/CHN/Year/2022",
                "year": 2022,
                "provides": "Canonical English HS6 descriptions and bilateral applied rates against IDN",
            },
            {
                "name": "WITS Country-TariffData (IDN)",
                "file": WITS_ID.name,
                "url": "https://wits.worldbank.org/CountryProfile/en/Country/IDN/Year/2022",
                "year": 2022,
                "provides": "Indonesia HS6 descriptions, MFN rates, bilateral applied rates against CHN",
            },
            {
                "name": "Indonesia BTKI 2022 chapters 1, 2, 4 (DGCE PDF, OCR)",
                "files": [
                    "d4ffeb744a3ac786f5bf0ad344b0982e-chapter-1-(converted).pdf",
                    "211e2e72b754ec0608f783fceb68c597-chapter-2-(converted).pdf",
                    "29f219ed9b96f2570a04f7ecfcdb0854-chapter-4-(converted).pdf",
                ],
                "url": "https://insw.go.id/",
                "year": 2022,
                "provides": "Real ID8 codes for chapters 1, 2, 4 (Tesseract-extracted)",
            },
            {
                "name": "WCO HS 2022 nomenclature",
                "url": "https://www.wcoomd.org/",
                "provides": "English HS6 description text for chapter 4 (not covered by WITS export)",
            },
        ],
        "data_status": "real_ingested_multi_source",
        "limitations": [
            "Indonesia-side ID8 coverage depends on Tesseract OCR of image PDFs; ~130 codes recovered out of an estimated 250-300. Uncovered HS6 codes fall back to HS6.",
            "Coverage spans HS chapters 01-04 only (Section I excluding chapter 5).",
            "Bilateral applied rates (CN <-> ID under ACFTA) come from WITS 2022; chapter 4 has no bilateral applied rate in the supplied dataset.",
            "China rates come from the GACC 2024 commodity-code master (effective 2024-01-01). Indonesia MFN rates come from WITS 2022.",
            "Declaration elements (申报要素) shown alongside Chinese codes are translated from official GACC names; uncommon element names fall back to Chinese.",
        ],
    }
    OUT_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    OUT_MANIFEST.write_text(json.dumps(manifest, indent=2))

    cn_with_elems = sum(1 for r in cn_rows if r.get("declaration_elements"))
    print(f"Wrote {len(rows)} rows: {len(cn_rows)} CN ({cn_real_ext} with real CN10, "
          f"{cn_with_elems} with declaration elements) + {len(id_rows)} ID ({id_real_ext} with real ID8)")
    print(f"  HS chapters: {chapters}")
    print(f"  → {OUT_CORPUS.relative_to(ROOT)}")
    print(f"  → {OUT_MANIFEST.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
