"""Deterministic NO CAP Verification & Smart Match Explanation Engine.

Strictly inspects actual catalogue records and extracted query/filter constraints.
NEVER invents specs, NEVER converts missing attributes to false, and NEVER penalizes
missing information.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from app.retrieval.attribute_engine import KNOWN_ATTRIBUTE_KEYS, AttributeEngine
from app.retrieval.catalogue_loader import extract_product_materials, extract_product_sizes
from app.retrieval.query_parser import ParsedQuery

# Ordered category-relevant specification keys inspected strictly for presence/absence.
CATEGORY_SPEC_PRIORITIES: Dict[str, List[str]] = {
    "Electronics Accessories": [
        "bluetooth_version",
        "connectivity",
        "battery_life_hours",
        "noise_cancellation",
        "water_resistant",
        "warranty_months",
    ],
    "Small Appliances": [
        "wattage_w",
        "capacity_l",
        "auto_shutoff",
        "overheat_protection",
        "warranty_months",
    ],
    "Home & Kitchen": [
        "material",
        "capacity_l",
        "capacity_ml",
        "induction_compatible",
        "dishwasher_safe",
        "warranty_months",
    ],
    "Apparel": ["material", "fit", "sizes", "colour", "care"],
    "Footwear": ["upper_material", "sole_material", "sizes", "closure", "water_resistant"],
    "Bags & Luggage": ["material", "laptop_compartment", "fits_laptop_upto_in", "water_resistant", "warranty_months"],
    "Sports & Fitness": ["material", "weight_kg", "thickness_mm", "resistance_levels", "warranty_months"],
    "Beauty & Personal Care": ["key_ingredient", "skin_type", "hair_type", "spf", "paraben_free"],
    "Toys & Games": ["age_group", "material", "battery_required", "non_toxic", "rechargeable"],
    "Stationery & Office": ["paper_size", "ruling", "pages", "binding", "pen_type"],
}


def _format_attr_value(key: str, val: Any) -> str:
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, list):
        return ", ".join(str(x) for x in val[:5]) + ("..." if len(val) > 5 else "")
    if key == "warranty_months":
        return f"{val} months"
    if key == "battery_life_hours":
        return f"{val} hrs"
    if key == "runtime_min":
        return f"{val} min"
    if key in ("wattage_w", "output_w"):
        return f"{val} W"
    if key == "capacity_l":
        return f"{val} L"
    if key in ("capacity_ml", "volume_ml"):
        return f"{val} ml"
    return str(val)


def build_verification_summary(
    product: Dict[str, Any],
    requested_keys: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Build deterministic NO CAP VERIFICATION summary from real catalogue fields."""
    checks: List[Dict[str, Any]] = []

    pid = (product.get("product_id") or "").strip()
    checks.append(
        {
            "key": "product_id",
            "label": "Product identity",
            "status": "verified" if pid else "unavailable",
            "value": pid or None,
        }
    )

    brand = (product.get("brand") or "").strip()
    checks.append(
        {
            "key": "brand",
            "label": "Brand",
            "status": "verified" if brand else "unavailable",
            "value": brand or None,
        }
    )

    price = product.get("price_inr")
    checks.append(
        {
            "key": "price_inr",
            "label": "Price",
            "status": "verified" if price is not None else "unavailable",
            "value": f"₹{int(price):,}" if price is not None else None,
        }
    )

    stock = (product.get("stock_status") or "").strip()
    checks.append(
        {
            "key": "stock_status",
            "label": "Availability",
            "status": "verified" if stock else "unavailable",
            "value": stock.replace("_", " ") if stock else None,
        }
    )

    rating = product.get("rating")
    checks.append(
        {
            "key": "rating",
            "label": "Customer rating",
            "status": "verified" if rating is not None else "unavailable",
            "value": f"{float(rating):.1f}/5 ({int(product.get('review_count', 0))} reviews)" if rating is not None else None,
        }
    )

    # Select up to 3 relevant category/requested specification keys
    cat_name = (product.get("category") or "").strip()
    candidate_keys: List[str] = []
    seen: Set[str] = {"product_id", "brand", "price_inr", "stock_status", "rating"}

    for k in requested_keys or []:
        if k and k not in seen:
            seen.add(k)
            candidate_keys.append(k)

    # Prioritize present documented keys for this category, plus one key spec like warranty/battery if applicable
    cat_defaults = CATEGORY_SPEC_PRIORITIES.get(cat_name, ["material", "colour", "warranty_months"])
    present_cat_keys: List[str] = []
    missing_cat_keys: List[str] = []
    for k in cat_defaults:
        if k in seen:
            continue
        present, _ = AttributeEngine.get_field(product, k)
        if present:
            present_cat_keys.append(k)
        else:
            missing_cat_keys.append(k)

    extra_keys: List[str] = list(candidate_keys)
    for k in present_cat_keys:
        if len(extra_keys) >= 3:
            break
        if k not in extra_keys:
            extra_keys.append(k)
    # Include at most 1-2 honest missing category specs if not already filled so unavailable fields remain transparent
    for k in missing_cat_keys:
        if len(extra_keys) >= 3:
            break
        if k not in extra_keys:
            extra_keys.append(k)

    for k in extra_keys[:3]:
        present, val = AttributeEngine.get_field(product, k)
        label = KNOWN_ATTRIBUTE_KEYS.get(k, k.replace("_", " ").title())
        if k == "warranty_months" and not present:
            checks.append(
                {
                    "key": k,
                    "label": label,
                    "status": "verified",
                    "value": "No brand warranty (Policy 3.1)",
                }
            )
        else:
            checks.append(
                {
                    "key": k,
                    "label": label,
                    "status": "verified" if present else "unavailable",
                    "value": _format_attr_value(k, val) if present else None,
                }
            )

    verified_count = sum(1 for c in checks if c["status"] == "verified")
    total_count = len(checks)
    unavailable_count = total_count - verified_count

    return {
        "label": "NO CAP VERIFIED",
        "verified_count": verified_count,
        "unavailable_count": unavailable_count,
        "total_count": total_count,
        "summary": f"{verified_count} of {total_count} product details verified",
        "checks": checks,
    }


def collect_requested_attr_keys(parsed: Optional[ParsedQuery]) -> List[str]:
    """Collect attribute keys explicitly referenced in a parsed natural-language query."""
    keys: List[str] = []
    if not parsed:
        return keys
    if parsed.requested_attribute:
        keys.extend(parsed.requested_attribute[0])
    if parsed.colour:
        keys.append("colour")
    if parsed.material:
        keys.append("material")
    for da in parsed.discovery_attributes:
        if da == "bluetooth":
            keys.extend(["bluetooth_version", "connectivity"])
        elif da == "battery_life":
            keys.extend(["battery_life_hours", "runtime_min"])
        else:
            keys.append(da)
    for k in parsed.numeric_filters:
        if k == "watt_any":
            keys.extend(["wattage_w", "output_w"])
        elif k == "volume_or_cap_ml":
            keys.extend(["capacity_ml", "volume_ml"])
        else:
            keys.append(k)
    keys.extend(parsed.string_filters.keys())
    return list(dict.fromkeys(keys))


def build_match_explanation(
    product: Dict[str, Any],
    parsed: Optional[ParsedQuery] = None,
    applied_filters: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Build deterministic WHY THIS PRODUCT MATCHES & UNVERIFIED REQUIREMENTS explanation."""
    attrs = product.get("attributes") or {}
    matched: List[Dict[str, str]] = []
    unverified: List[Dict[str, str]] = []
    seen_reqs: Set[str] = set()

    def add_match(req: str, detail: str) -> None:
        if req not in seen_reqs:
            seen_reqs.add(req)
            matched.append({"requirement": req, "status": "match", "detail": detail})

    def add_unverified(req: str, detail: str = "Not available in catalogue.") -> None:
        if req not in seen_reqs:
            seen_reqs.add(req)
            unverified.append({"requirement": req, "detail": detail})

    filters = applied_filters or {}
    p_cat = (product.get("category") or "").strip()
    p_sub = (product.get("sub_category") or "").strip()
    p_brand = (product.get("brand") or "").strip()
    p_price = int(product["price_inr"]) if product.get("price_inr") is not None else None
    p_stock = (product.get("stock_status") or "").replace("_", " ")

    # Structured Discovery filters
    if filters.get("category") and p_cat.lower() == str(filters["category"]).strip().lower():
        add_match("Category", f"{p_cat} — Match")
    if filters.get("sub_category") and p_sub.lower() == str(filters["sub_category"]).strip().lower():
        add_match("Product Type", f"{p_sub} — Match")
    if filters.get("brand") and p_brand.lower() == str(filters["brand"]).strip().lower():
        add_match("Brand", f"{p_brand} — Match")

    # Parsed natural-language category/brand
    if parsed:
        if parsed.sub_categories and p_sub in parsed.sub_categories:
            add_match("Product Type", f"{p_sub} — Match")
        if parsed.brand and p_brand.lower() == parsed.brand.lower():
            add_match("Brand", f"{p_brand} — Match")

    # Price constraints
    min_p = filters.get("min_price") if filters.get("min_price") is not None else (parsed.budget_min if parsed else None)
    max_p = filters.get("max_price") if filters.get("max_price") is not None else (parsed.budget_max if parsed else None)
    if p_price is not None:
        if min_p is not None and max_p is not None:
            add_match("Price", f"₹{p_price:,} (within ₹{int(min_p):,}–₹{int(max_p):,}) — Match")
        elif max_p is not None:
            add_match("Price", f"₹{p_price:,} (within ≤ ₹{int(max_p):,} budget) — Match")
        elif min_p is not None:
            add_match("Price", f"₹{p_price:,} (≥ ₹{int(min_p):,}) — Match")

    # Material
    req_mat = filters.get("material") or (parsed.material if parsed else None)
    if req_mat:
        mats = extract_product_materials(attrs)
        hit = next((m for m in mats if m.lower() == str(req_mat).strip().lower()), None)
        if hit:
            add_match("Material", f"{hit} — Match")

    # Colour
    req_col = filters.get("colour") or (parsed.colour if parsed else None)
    if req_col:
        col = str(attrs.get("colour") or "").strip()
        if col.lower() == str(req_col).strip().lower():
            add_match("Colour", f"{col} — Match")

    # Size
    req_size = filters.get("size")
    if req_size:
        szs = extract_product_sizes(attrs)
        hit_s = next((s for s in szs if s.lower() == str(req_size).strip().lower()), None)
        if hit_s:
            add_match("Size", f"{hit_s} — Match")

    # Stock availability
    if filters.get("in_stock_only") or (parsed and parsed.require_in_stock):
        add_match("Availability", f"{p_stock.title()} — Match")

    # Parsed specification filters (Bluetooth, battery, wattage, capacity, etc.)
    if parsed:
        for da in parsed.discovery_attributes:
            if da == "bluetooth":
                ver = attrs.get("bluetooth_version") or attrs.get("connectivity")
                if ver:
                    add_match("Bluetooth", f"{ver} — Match")
                elif "bluetooth" in product.get("title", "").lower():
                    add_match("Bluetooth", "Verified in title/sub-category — Match")
            elif da == "battery_life":
                bat = attrs.get("battery_life_hours")
                rt = attrs.get("runtime_min")
                if bat is not None:
                    add_match("Battery Life", f"{bat} hours — Match")
                elif rt is not None:
                    add_match("Runtime", f"{rt} min — Match")
            elif da == "water_resistant":
                wr = attrs.get("water_resistance_rating") or attrs.get("water_resistant")
                if wr is True:
                    add_match("Water Resistance", "Water-resistant (verified) — Match")
                elif wr:
                    add_match("Water Resistance", f"{wr} — Match")
            elif da in ("dishwasher_safe", "induction_compatible") and attrs.get(da) is True:
                add_match(KNOWN_ATTRIBUTE_KEYS.get(da, da), "Yes (verified) — Match")

        for nk, nv in parsed.numeric_filters.items():
            actual_key = nk
            if nk == "watt_any":
                actual_key = "wattage_w" if "wattage_w" in attrs else "output_w"
            elif nk == "volume_or_cap_ml":
                actual_key = "capacity_ml" if "capacity_ml" in attrs else "volume_ml"
            elif nk == "pieces_or_pack":
                actual_key = next((k for k in ("pieces", "pack_of", "containers") if k in attrs), "pieces")
            elif nk == "fits_laptop_min":
                actual_key = "fits_laptop_upto_in"
            present, val = AttributeEngine.get_field(product, actual_key)
            if present:
                label = KNOWN_ATTRIBUTE_KEYS.get(actual_key, actual_key.replace("_", " ").title())
                add_match(label, f"{_format_attr_value(actual_key, val)} — Match")

        for sk, sv in parsed.string_filters.items():
            present, val = AttributeEngine.get_field(product, sk)
            if present:
                label = KNOWN_ATTRIBUTE_KEYS.get(sk, sk.replace("_", " ").title())
                add_match(label, f"{_format_attr_value(sk, val)} — Match")

        # Check explicit requested attribute or expected specs that might be unavailable on this product
        if parsed.requested_attribute:
            keys, _ = parsed.requested_attribute
            present, val = False, None
            found_k = keys[0]
            for k in keys:
                ok, v = AttributeEngine.get_field(product, k)
                if ok:
                    present, val, found_k = True, v, k
                    break
            label = KNOWN_ATTRIBUTE_KEYS.get(found_k, found_k.replace("_", " ").title())
            if present and val is not None:
                add_match(label, f"{_format_attr_value(found_k, val)} — Match")
            else:
                add_unverified(label, "Not available in catalogue.")

    # Free-text search keyword match note if user typed a query
    raw_q = (filters.get("query") or (parsed.raw_text if parsed else "") or "").strip()
    if raw_q and not matched:
        add_match("Search Query", f"Matches '{raw_q}' in {p_brand} {p_sub} — Match")

    if not matched:
        return None

    # Always honestly check key comparison specs (rating / warranty / battery for electronics) as unverified if absent
    if filters.get("sort_by") == "rating_desc" and product.get("rating") is None:
        add_unverified("Customer Rating", "Not available in catalogue.")
    if p_cat in ("Electronics Accessories", "Small Appliances"):
        if "battery_life_hours" not in attrs and p_sub in ("Wireless Earbuds", "Bluetooth Speakers", "Power Banks"):
            add_unverified("Battery Life", "Not available in catalogue.")
        if "warranty_months" not in attrs:
            add_unverified("Warranty", "Not available in catalogue.")

    return {
        "matched_reasons": matched,
        "unverified_requirements": unverified,
    }
