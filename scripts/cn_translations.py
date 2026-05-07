"""Chinese → English translation table for the China customs declaration
elements (申报要素) that appear in the GACC 2024 commodity-code master.

Coverage: the most common element names seen in HS chapters 01-04. Names not
in this map fall back to the original Chinese (better than fabricating).

Source: WCO and GACC published declaration-element guidelines (public).
"""
from __future__ import annotations

DECLARATION_ELEMENT_EN: dict[str, str] = {
    # Identity / branding
    "品牌类型": "Brand type",
    "品牌（中文或外文名称）": "Brand name (Chinese or foreign)",
    "英文品名": "English product name",
    "GTIN": "GTIN",
    "CAS": "CAS number",
    "其他": "Other",

    # Trade flow / preferences
    "出口享惠情况": "Export preferential-treatment status",

    # Biology / nomenclature
    "拉丁学名": "Latin scientific name",
    "品种": "Species / breed",
    "是否改良种用": "Whether for pure-bred breeding",
    "是否为种苗": "Whether for seedling",

    # State / processing
    "制作或保存方法（冻）": "Method of preparation or preservation (frozen)",
    "制作或保存方法（鲜、冷）": "Method of preparation or preservation (fresh, chilled)",
    "制作或保存方法（鲜、冷、冻）": "Method of preparation or preservation (fresh / chilled / frozen)",
    "制作或保存方法（活、鲜、冷）": "Method of preparation or preservation (live / fresh / chilled)",
    "制作或保存方法（活、鲜、冷等）": "Method of preparation or preservation (live / fresh / chilled, etc.)",
    "制作或保存方法（干、盐腌、盐渍等）": "Method of preparation or preservation (dried, salted, in brine, etc.)",
    "制作或保存方法（干、熏、盐腌、盐渍等）": "Method of preparation or preservation (dried, smoked, salted, in brine, etc.)",
    "加工方法（带骨、去骨）": "Processing method (with bone / boneless)",
    "状态（带壳、去壳）": "State (in shell / shelled)",
    "状态（活）": "State (live)",
    "状态（整头、半头）": "State (whole / half carcass)",
    "用途（食用）": "Use (for human consumption)",
    "用途": "Use / purpose",

    # Quantity / specs
    "包装规格": "Packing specification",
    "个体重量": "Individual weight",
    "个体重量[如1000-2000克/条（块）等]": "Individual weight (e.g., 1000-2000 g per piece)",
    "个体重量［如1000～2000克/片（块）等］": "Individual weight (e.g., 1000-2000 g per slice)",
    "成分含量": "Component content",
    "是否带皮、刺、鳞、鳍": "Whether with skin / spines / scales / fins",
    "杂碎请列明具体种类": "Specify offal type",

    # Establishment / origin
    "厂号": "Establishment registration number",
    "产地": "Country of origin",
    "原产国（地区）": "Country (region) of origin",
}


def translate_element_name(zh: str) -> str:
    """Return the English name; fall back to the Chinese string if unmapped."""
    if zh in DECLARATION_ELEMENT_EN:
        return DECLARATION_ELEMENT_EN[zh]
    # try to handle minor variations
    base = zh.split("（")[0].split("[")[0].strip()
    if base in DECLARATION_ELEMENT_EN:
        return DECLARATION_ELEMENT_EN[base]
    return zh  # honest fallback
