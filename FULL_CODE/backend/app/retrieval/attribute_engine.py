"""Attribute Engine covering all 158 documented R3 catalogue keys.

CRITICAL INVARIANT:
    MISSING MEANS UNKNOWN. NEVER CONVERT MISSING / NULL / ABSENT ATTRIBUTES TO FALSE.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from app.retrieval.multilingual import normalize_multilingual_query


# Complete registry of known attribute keys from official R3 data dictionary & catalogue
KNOWN_ATTRIBUTE_KEYS: Dict[str, str] = {
    # Common & Apparel
    "colour": "Colour",
    "gender": "Gender",
    "sizes": "Available Sizes",
    "material": "Material",
    "fit": "Fit",
    "neck": "Neckline",
    "sleeve": "Sleeve",
    "pattern": "Pattern",
    "occasion": "Occasion",
    "rise": "Rise",
    "length": "Length",
    "care": "Care Instructions",
    "saree_length_m": "Saree Length (m)",
    "blouse_piece": "Blouse Piece Included",
    "hooded": "Hooded",
    "zip_pockets": "Zip Pockets",
    # Footwear
    "upper_material": "Upper Material",
    "sole_material": "Sole Material",
    "closure": "Closure",
    "style": "Style",
    "embroidered": "Embroidered",
    "weight_g": "Weight (g)",
    # Water resistance & Electronics
    "water_resistant": "Water Resistant",
    "water_resistance_rating": "Water Resistance Rating",
    "battery_life_hours": "Battery Life (hrs)",
    "runtime_min": "Runtime (min)",
    "bluetooth_version": "Bluetooth Version",
    "noise_cancellation": "Noise Cancellation (ANC)",
    "has_mic": "Built-in Microphone",
    "connectivity": "Connectivity",
    "connector": "Connector",
    "cable_type": "Cable Type",
    "ports": "Ports",
    "cable_included": "Cable Included",
    "braided": "Braided Cable",
    "dpi": "DPI",
    "layout": "Keyboard Layout",
    "backlit": "Backlit",
    "adjustable": "Adjustable",
    "charging_port": "Charging Port",
    "cordless": "Cordless",
    "washable": "Washable",
    "length_settings": "Length Settings",
    "output_w": "Output Power (W)",
    "capacity_mah": "Battery Capacity (mAh)",
    "cable_length_m": "Cable Length (m)",
    "length_m": "Length (m)",
    # Kitchen & Home
    "capacity_l": "Capacity (L)",
    "capacity_ml": "Capacity (ml)",
    "volume_ml": "Volume (ml)",
    "diameter_cm": "Diameter (cm)",
    "thickness_mm": "Thickness (mm)",
    "length_cm": "Length (cm)",
    "length_ft": "Length (ft)",
    "height_cm": "Height (cm)",
    "sweep_mm": "Sweep (mm)",
    "fits_laptop_upto_in": "Fits Laptop Up To (in)",
    "induction_compatible": "Induction Compatible",
    "dishwasher_safe": "Dishwasher Safe",
    "microwave_safe": "Microwave Safe",
    "bpa_free": "BPA Free",
    "insulated": "Insulated",
    "leak_proof": "Leak Proof",
    "airtight": "Airtight",
    "lid_included": "Lid Included",
    "lid_type": "Lid Type",
    "pieces": "Pieces",
    "containers": "Containers",
    "pack_of": "Pack Of",
    "pillow_covers": "Pillow Covers",
    "thread_count": "Thread Count",
    "gsm": "GSM",
    "bed_size": "Bed Size",
    "blackout": "Blackout",
    "non_sticky": "Non-Sticky",
    # Small Appliances
    "wattage_w": "Wattage (W)",
    "jars": "Number of Jars",
    "speed_settings": "Speed Settings",
    "heat_settings": "Heat Settings",
    "browning_levels": "Browning Levels",
    "preset_menus": "Preset Menus",
    "slices": "Slices",
    "max_temp_c": "Max Temp (°C)",
    "auto_shutoff": "Auto Shut-Off",
    "overload_protection": "Overload Protection",
    "overheat_protection": "Overheat Protection",
    "oscillation": "Oscillation",
    "iron_type": "Iron Type",
    "fan_type": "Fan Type",
    "heater_type": "Heater Type",
    "plate_type": "Plate Type",
    "plate_material": "Plate Material",
    "soleplate": "Soleplate",
    "foldable": "Foldable",
    "warranty_months": "Brand Warranty (months)",
    "blade_material": "Blade Material",
    "handle_material": "Handle Material",
    # Beauty
    "key_ingredient": "Key Ingredient",
    "skin_type": "Skin Type",
    "hair_type": "Hair Type",
    "spf": "SPF",
    "pa_rating": "PA Rating",
    "paraben_free": "Paraben Free",
    "sulphate_free": "Sulphate Free",
    "flavour": "Flavour",
    "fragrance_family": "Fragrance Family",
    "kind": "Type / Kind",
    # Sports
    "weight_kg": "Weight (kg)",
    "willow": "Willow Type",
    "ball_type": "Ball Type",
    "bat_size": "Bat Size",
    "ball_size": "Ball Size",
    "stitching": "Stitching",
    "strung": "Pre-Strung",
    "anti_slip": "Anti-Slip",
    "carry_strap": "Carry Strap",
    "ball_bearing": "Ball Bearing",
    "resistance_levels": "Resistance Levels",
    "wrist_support": "Wrist Support",
    # Bags & Luggage
    "laptop_compartment": "Laptop Compartment",
    "compartments": "Compartments",
    "shell": "Shell Type",
    "luggage_size": "Luggage Size",
    "wheels": "Wheels",
    "lock_type": "Lock Type",
    "shoe_compartment": "Shoe Compartment",
    "bag_type": "Bag Type",
    "card_slots": "Card Slots",
    "rfid_blocking": "RFID Blocking",
    "rain_cover": "Rain Cover",
    # Toys
    "age_group": "Age Group",
    "theme": "Theme",
    "animal": "Animal",
    "scale": "Scale",
    "rechargeable": "Rechargeable",
    "range_m": "Control Range (m)",
    "players": "Players",
    "game_type": "Game Type",
    "puzzle_theme": "Puzzle Theme",
    "craft_theme": "Craft Theme",
    "stem_theme": "STEM Theme",
    "battery_required": "Battery Required",
    "non_toxic": "Non-Toxic",
    # Stationery
    "ruling": "Ruling",
    "paper_size": "Paper Size",
    "binding": "Binding",
    "pages": "Pages",
    "pen_type": "Pen Type",
    "ink_colour": "Ink Colour",
    "tip_mm": "Tip Size (mm)",
    "grade": "Grade",
    "eraser_tip": "Eraser Tip",
    "file_type": "File Type",
    "sheets": "Sheets",
    "colour_type": "Colour Type",
    "calculator_type": "Calculator Type",
    "digits": "Digits",
    "power": "Power Source",
}

TOP_LEVEL_FIELDS: Dict[str, str] = {
    "product_id": "Product ID",
    "price_inr": "Selling Price (INR)",
    "mrp_inr": "MRP (INR)",
    "discount_inr": "Discount (INR)",
    "stock_status": "Stock Status",
    "rating": "Customer Rating",
    "review_count": "Review Count",
    "brand": "Brand",
    "category": "Category",
    "sub_category": "Sub-Category",
}

# Unanswerable attribute patterns that are NOT stored anywhere in the R3 catalogue
UNANSWERABLE_ATTR_PATTERNS = [
    (re.compile(r"\bmade in india\b|\bcountry of origin\b|\bmanufactured in\b|\bkahan bana\b|\bindian brand\b", re.I), "country_of_origin"),
    (re.compile(r"\b(?:full )?charge hone me\b|\bcharging time\b|\bkitna time lagta hai charge\b|\bhow long to charge\b", re.I), "charging_time"),
    (re.compile(r"\bexpiry\b|\bshelf life\b|\bexpire\b|\bmfg date\b", re.I), "expiry_date"),
    (re.compile(r"\bdelivery date\b|\bkab tak aayega\b|\bkab deliver\b", re.I), "exact_delivery_date"),
]


@dataclass
class AttributeCheckResult:
    key: str
    present: bool
    value: Any
    answer_boolean: Optional[bool] = None
    explanation: str = ""
    policy_citation: Optional[str] = None


class AttributeEngine:
    """Deterministic attribute accessor and natural-language attribute query mapper."""

    # Ordered list of (regex, candidate keys in priority order, mode)
    QUERY_MAPPINGS: List[Tuple[re.Pattern[str], List[str], str]] = [
        (re.compile(r"\b(?:water[- ]*resistant|water[- ]*proof|paani\s*me\s*chal\w*|baarish\s*me\s*bhig\w*|swimming|ipx\d*)\b", re.I), ["water_resistant", "water_resistance_rating"], "water_resistance"),
        (re.compile(r"\bdishwasher\b", re.I), ["dishwasher_safe"], "bool"),
        (re.compile(r"\binduction\b", re.I), ["induction_compatible"], "bool"),
        (re.compile(r"\bmicrowave\s*safe\b|(?!.*\boven\b)\bmicrowave\b", re.I), ["microwave_safe"], "bool"),
        (re.compile(r"\bparaben\b", re.I), ["paraben_free"], "bool"),
        (re.compile(r"\bsulph?ate\b", re.I), ["sulphate_free"], "bool"),
        (re.compile(r"\bbpa\b", re.I), ["bpa_free"], "bool"),
        (re.compile(r"\bleak\s*proof\b", re.I), ["leak_proof"], "bool"),
        (re.compile(r"\bairtight\b", re.I), ["airtight"], "bool"),
        (re.compile(r"\binsulated\b", re.I), ["insulated"], "bool"),
        (re.compile(r"\b(?:active\s+noise\s+cancel\w*|noise\s*cancel\w*|anc)\b", re.I), ["noise_cancellation"], "bool"),
        (re.compile(r"\b(?:has\s*mic|built[- ]?in\s*mic|microphone|\bmic\b)\b", re.I), ["has_mic"], "bool"),
        (re.compile(r"\bbluetooth\b", re.I), ["bluetooth_version", "connectivity"], "bluetooth"),
        (re.compile(r"\brechargeable\b", re.I), ["rechargeable"], "bool"),
        (re.compile(r"\bbattery\s*required\b|\bneeds?\s*batter(?:y|ies)\b", re.I), ["battery_required"], "bool"),
        (re.compile(r"\bnon[- ]?toxic\b|\bchild\s*safe\b", re.I), ["non_toxic"], "bool"),
        (re.compile(r"\b(?:suitable\s*for\s*(?:children|kids)|age\s*group|what\s*age|kitne\s*saal)\b", re.I), ["age_group"], "value"),
        (re.compile(r"\b(?:ingredients?|kya\s*dala|made\s*with\s*what\s*ingredient)\b", re.I), ["key_ingredient"], "value"),
        (re.compile(r"\bskin\s*type\b", re.I), ["skin_type"], "value"),
        (re.compile(r"\bhair\s*type\b", re.I), ["hair_type"], "value"),
        (re.compile(r"\bpa\s*rating\b", re.I), ["pa_rating"], "value"),
        (re.compile(r"\bspf\b", re.I), ["spf"], "value"),
        (re.compile(r"\bfragrance\b|\bscent\b", re.I), ["fragrance_family"], "value"),
        (re.compile(r"\bflavour\b|\bflavor\b", re.I), ["flavour"], "value"),
        (re.compile(r"\bcordless\b", re.I), ["cordless"], "bool"),
        (re.compile(r"\bfoldable\b", re.I), ["foldable"], "bool"),
        (re.compile(r"\bbacklit\b|\bback\s*light\b", re.I), ["backlit"], "bool"),
        (re.compile(r"\bbraided\b", re.I), ["braided"], "bool"),
        (re.compile(r"\bblackout\b", re.I), ["blackout"], "bool"),
        (re.compile(r"\banti[- ]?slip\b", re.I), ["anti_slip"], "bool"),
        (re.compile(r"\boscillat\w*\b", re.I), ["oscillation"], "bool"),
        (re.compile(r"\bnon[- ]?stick\w*\b", re.I), ["non_sticky"], "bool"),
        (re.compile(r"\bshoe\s*compartment\b", re.I), ["shoe_compartment"], "bool"),
        (re.compile(r"\blaptop\b.*\b(?:aayega|fit|compartment|size)\b|\b(?:aayega|fit)\b.*\blaptop\b", re.I), ["fits_laptop_upto_in", "laptop_compartment"], "laptop_fit"),
        (re.compile(r"\b(?:how\s*many\s*)?compartments?\b|\bpockets?\b", re.I), ["compartments"], "value"),
        (re.compile(r"\block\s*type\b|\bnumber\s*lock\b|\btsa\s*lock\b", re.I), ["lock_type"], "value"),
        (re.compile(r"\bwheels?\b", re.I), ["wheels"], "value"),
        (re.compile(r"\bshell\b", re.I), ["shell"], "value"),
        (re.compile(r"\bauto\s*(?:shut\s*off|cut\s*off|cutoff)\b", re.I), ["auto_shutoff"], "bool"),
        (re.compile(r"\boverheat\b", re.I), ["overheat_protection"], "bool"),
        (re.compile(r"\boverload\b", re.I), ["overload_protection"], "bool"),
        (re.compile(r"\b(?:washing\s*machine|ghar\s*pe\s*dho|dry\s*clean|machine\s*wash|hand\s*wash|dhul\s*sakt)\b", re.I), ["care", "washable"], "care"),
        (re.compile(r"\bwashable\b", re.I), ["washable", "care"], "care"),
        (re.compile(r"\b(?:warranty|guarantee)\b", re.I), ["warranty_months"], "warranty"),
        (re.compile(r"\bbattery\s*capacity\b|\bmah\b", re.I), ["capacity_mah"], "value"),
        (re.compile(r"\b(?:battery\s*backup|kitna\s*chalega|battery\s*life|runtime)\b", re.I), ["battery_life_hours", "runtime_min"], "value"),
        (re.compile(r"\bcharging\s*port\b", re.I), ["charging_port", "connector"], "value"),
        (re.compile(r"\bports?\b", re.I), ["ports"], "value"),
        (re.compile(r"\bconnectivity\b|\bwired\s*or\s*wireless\b", re.I), ["connectivity", "bluetooth_version"], "value"),
        (re.compile(r"\bconnector\b|\bcable\s*type\b", re.I), ["connector", "cable_type", "charging_port"], "value"),
        (re.compile(r"\bcable\s*length\b", re.I), ["cable_length_m", "length_m"], "value"),
        (re.compile(r"\bdpi\b", re.I), ["dpi"], "value"),
        (re.compile(r"\bkeyboard\s*layout\b|\blayout\b", re.I), ["layout"], "value"),
        (re.compile(r"\b(?:material|fabric|cloth|made\s*of|kis\s*cheez\s*ka\s*bana)\b", re.I), ["material", "upper_material", "sole_material", "plate_material", "blade_material", "handle_material"], "value"),
        (re.compile(r"\bsole\s*(?:type|material)?\b", re.I), ["sole_material", "soleplate"], "value"),
        (re.compile(r"\bupper\s*material\b", re.I), ["upper_material"], "value"),
        (re.compile(r"\bclosure\b", re.I), ["closure"], "value"),
        (re.compile(r"\b(?:fit|fitting)\b", re.I), ["fit"], "value"),
        (re.compile(r"\bneck(?:line)?\b", re.I), ["neck"], "value"),
        (re.compile(r"(?<!laptop\s)\bsleeves?\b", re.I), ["sleeve"], "value"),
        (re.compile(r"\bpattern\b", re.I), ["pattern"], "value"),
        (re.compile(r"\boccasion\b", re.I), ["occasion"], "value"),
        (re.compile(r"\bcapacity\b|\bkitna\s*(?:litre|ml|l)\b", re.I), ["capacity_l", "capacity_ml", "volume_ml", "capacity_mah"], "value"),
        (re.compile(r"\bvolume\b", re.I), ["volume_ml", "capacity_ml", "capacity_l"], "value"),
        (re.compile(r"\b(?:kitni\s*moti|moti|thickness|thick)\b", re.I), ["thickness_mm"], "value"),
        (re.compile(r"\b(?:kitne\s*watt|wattage|watt\s*ka|power\s*consumption)\b", re.I), ["wattage_w", "output_w"], "value"),
        (re.compile(r"\b(?:weight|wajan|bhaar|kitna\s*heavy)\b", re.I), ["weight_g", "weight_kg"], "value"),
        (re.compile(r"\b(?:thread\s*count|gsm)\b", re.I), ["thread_count", "gsm"], "value"),
        (re.compile(r"\bruling\b|\bruled\b", re.I), ["ruling"], "value"),
        (re.compile(r"\bpaper\s*size\b", re.I), ["paper_size"], "value"),
        (re.compile(r"\bbinding\b", re.I), ["binding"], "value"),
        (re.compile(r"\bpages?\b", re.I), ["pages"], "value"),
        (re.compile(r"\bpen\s*type\b", re.I), ["pen_type"], "value"),
        (re.compile(r"\bink\s*colour\b|\bink\s*color\b", re.I), ["ink_colour"], "value"),
        (re.compile(r"\bhow\s*many\s*jars\b|\bjars\b", re.I), ["jars"], "value"),
        (re.compile(r"\bspeed\s*settings?\b", re.I), ["speed_settings"], "value"),
        (re.compile(r"\bheat\s*settings?\b", re.I), ["heat_settings"], "value"),
        (re.compile(r"\bresistance\s*levels?\b", re.I), ["resistance_levels"], "value"),
        (re.compile(r"\bblouse\s*piece\b", re.I), ["blouse_piece"], "bool"),
        (re.compile(r"\brain\s*cover\b", re.I), ["rain_cover"], "bool"),
        (re.compile(r"\brfid\b", re.I), ["rfid_blocking"], "bool"),
        (re.compile(r"\bhood(?:ed)?\b", re.I), ["hooded"], "bool"),
        (re.compile(r"\bzip\s*pockets?\b", re.I), ["zip_pockets"], "bool"),
        (re.compile(r"\b(?:saal\s*ke\s*bacche\s*ka\s*size|sizes?\s*(?:milega|available|hai|are)|what\s*sizes?)\b", re.I), ["sizes", "luggage_size", "bed_size", "paper_size", "bat_size", "ball_size"], "sizes"),
        (re.compile(r"\bwireless\b", re.I), ["wireless", "connectivity", "bluetooth_version"], "wireless"),
        (re.compile(r"\b(?:colou?rs?|shade)\b", re.I), ["colour", "ink_colour"], "value"),
        (re.compile(r"\bbrand\b", re.I), ["brand"], "value"),
        (re.compile(r"\b(?:product\s*)?descriptions?\b", re.I), ["description"], "value"),
        (re.compile(r"\bbattery\b", re.I), ["battery_life_hours", "runtime_min", "capacity_mah", "battery_required"], "value"),
        (re.compile(r"\bdiscount\b|\bkitna\s*off\b", re.I), ["discount_inr"], "discount"),
        (re.compile(r"\bmrp\b", re.I), ["mrp_inr"], "price"),
        (re.compile(r"(?<!waterproof\s)(?<!water[- ]resistance\s)(?<!water\s)(?<!pa\s)\b(?:customer\s+)?(?:rating|stars?|reviews?)\b", re.I), ["rating", "review_count"], "rating_reviews"),
    ]

    @staticmethod
    def get_field(product: Dict[str, Any], field: str) -> Tuple[bool, Any]:
        """Retrieve a field strictly: 0 and False are valid present values; empty/None/absent are missing."""
        if field == "discount_inr":
            return True, int(product["mrp_inr"]) - int(product["price_inr"])
        if field in ("price_inr", "mrp_inr", "review_count"):
            val = product.get(field)
            if val is None or (isinstance(val, str) and val.strip() == ""):
                return False, None
            return True, val
        if field in ("product_id", "stock_status", "brand", "category", "sub_category", "title", "description"):
            val = product.get(field)
            if val is None or (isinstance(val, str) and val.strip() == ""):
                return False, None
            return True, val
        if field == "rating":
            val = product.get("rating")
            return (val is not None), val
        attrs = product.get("attributes") or {}
        if field not in attrs:
            return False, None
        val = attrs[field]
        if isinstance(val, bool):
            return True, val
        if isinstance(val, (int, float)):
            return True, val
        if val is None or (isinstance(val, str) and val.strip() == "") or (isinstance(val, (list, dict)) and len(val) == 0):
            return False, None
        return True, val

    @classmethod
    def detect_unanswerable_topic(cls, query: str) -> Optional[str]:
        norm_q = normalize_multilingual_query(query)
        for rx, name in UNANSWERABLE_ATTR_PATTERNS:
            if rx.search(norm_q):
                return name
        return None

    @classmethod
    def detect_requested_attributes(cls, query: str) -> List[Tuple[List[str], str]]:
        """Detect all distinct requested attributes in a single- or multi-attribute question."""
        norm_q = normalize_multilingual_query(query)
        found: List[Tuple[List[str], str]] = []
        seen_primary: set[str] = set()
        for rx, keys, mode in cls.QUERY_MAPPINGS:
            if rx.search(norm_q):
                sig = keys[0]
                # Avoid duplicating ink_colour with generic colour or specific battery with generic battery
                if sig == "colour" and "ink_colour" in seen_primary:
                    continue
                if sig == "battery_life_hours" and (seen_primary & {"battery_life_hours", "capacity_mah", "battery_required"}):
                    continue
                if sig not in seen_primary:
                    seen_primary.add(sig)
                    for k in keys:
                        seen_primary.add(k)
                    found.append((keys, mode))

        q_low = norm_q.lower()
        q_tokens = set(re.findall(r"[a-z0-9]+", q_low))
        for k, human in KNOWN_ATTRIBUTE_KEYS.items():
            if k in seen_primary:
                continue
            phrase_k = k.replace("_", " ").lower()
            phrase_h = human.lower()
            if (" " in phrase_k and re.search(rf"\b{re.escape(phrase_k)}\b", q_low)) or (
                " " in phrase_h and re.search(rf"\b{re.escape(phrase_h)}\b", q_low)
            ):
                seen_primary.add(k)
                found.append(([k], "value"))
                continue
            key_toks = [t for t in k.split("_") if len(t) >= 3]
            if len(key_toks) >= 2 and all(t in q_tokens for t in key_toks):
                seen_primary.add(k)
                found.append(([k], "value"))
        return found

    @classmethod
    def detect_requested_attribute(cls, query: str) -> Optional[Tuple[List[str], str]]:
        matches = cls.detect_requested_attributes(query)
        return matches[0] if matches else None

    @staticmethod
    def investigate_warranty(product: Dict[str, Any]) -> Tuple[str, Any, str]:
        """Search product attributes and details for warranty_months; apply Policy 3.1 when absent."""
        attrs = product.get("attributes") or {}
        val = attrs.get("warranty_months")
        if val is not None and val != "":
            return "verified", val, f"{val} months brand warranty"

        for k, v in attrs.items():
            if "warranty" in k.lower() and v is not None and v != "":
                return "verified", v, f"Verified warranty detail ({k.replace('_', ' ')}): {v}"

        combined_text = f"{product.get('title', '')}. {product.get('description', '')}".strip()
        if combined_text:
            m_dur = re.search(
                r"\b(\d+)\s*(month|months|year|years|yr|yrs)[- ]*(?:brand\s+|manufacturer\s+|seller\s+)?warranty\b",
                combined_text,
                re.I,
            )
            if m_dur:
                return "verified", m_dur.group(0), f"Verified from product details: {m_dur.group(0)}"

        return (
            "policy_no_warranty",
            None,
            "This product does not include a brand warranty, according to Policy 3.1.",
        )

    @classmethod
    def check_product_attribute(
        cls,
        product: Dict[str, Any],
        keys: List[str],
        mode: str,
        query: str,
        applicable_keys: Optional[set] = None,
    ) -> AttributeCheckResult:
        """Evaluate a specific requested attribute against a single product strictly."""
        query = normalize_multilingual_query(query)
        # Special Policy 3.1 warranty rule
        if mode == "warranty":
            w_status, w_val, w_expl = cls.investigate_warranty(product)
            if w_status == "verified":
                return AttributeCheckResult(
                    key="warranty_months",
                    present=True,
                    value=w_val,
                    explanation=w_expl,
                    policy_citation="3.1",
                )
            return AttributeCheckResult(
                key="warranty_months",
                present=True,
                value=None,
                answer_boolean=False,
                explanation=(
                    "This product does not include a brand warranty, according to Policy 3.1 "
                    "(eligible items remain covered by the 30-day return policy under Section 1)."
                ),
                policy_citation="3.1",
            )

        # Rating & review count (handles empty rating cleanly while preserving review_count = 0)
        if mode == "rating_reviews":
            has_r, r_val = cls.get_field(product, "rating")
            has_rc, rc_val = cls.get_field(product, "review_count")
            rc_num = int(rc_val) if has_rc and rc_val is not None else 0
            if not has_r or r_val is None:
                return AttributeCheckResult(
                    key="rating",
                    present=True,
                    value=None,
                    explanation=f"No customer rating is available in the catalogue ({rc_num} reviews).",
                )
            return AttributeCheckResult(
                key="rating",
                present=True,
                value=r_val,
                explanation=f"Customer rating is {float(r_val):.1f}/5 ({rc_num} reviews).",
            )

        # Check which key exists on this product
        found_key: Optional[str] = None
        found_val: Any = None
        for k in keys:
            present, val = cls.get_field(product, k)
            if present:
                found_key = k
                found_val = val
                break

        if found_key is None:
            if keys[0] == "product_id":
                return AttributeCheckResult(
                    key="product_id",
                    present=False,
                    value=None,
                    explanation="Product ID is not specified in the product catalogue.",
                )
            if keys[0] == "rating":
                return AttributeCheckResult(
                    key="rating",
                    present=False,
                    value=None,
                    explanation="No customer rating is available.",
                )
            if keys[0] == "description":
                return AttributeCheckResult(
                    key="description",
                    present=False,
                    value=None,
                    explanation="No product description is available.",
                )
            size_keys = {"sizes", "bed_size", "bat_size", "ball_size", "luggage_size"}
            is_size_query = any(k in size_keys for k in keys)
            raw_label = KNOWN_ATTRIBUTE_KEYS.get(keys[0], keys[0].replace("_", " "))
            attr_label = "Size" if is_size_query else raw_label[:1].upper() + raw_label[1:]
            if applicable_keys is not None and not any(k in applicable_keys for k in keys):
                expl = (
                    "Size is not applicable to this type of product and is not specified in the product catalogue."
                    if is_size_query
                    else f"{attr_label} is not applicable to this product type and is not specified in the product catalogue."
                )
            else:
                expl = (
                    "Size information is not specified in the product catalogue."
                    if is_size_query
                    else f"{attr_label} is not specified in the product catalogue."
                )
            return AttributeCheckResult(
                key=keys[0],
                present=False,
                value=None,
                explanation=expl,
            )

        if mode == "water_resistance":
            asking_waterproof = bool(re.search(r"\bwater\s*proof\b", query, re.I)) and not bool(
                re.search(r"\bwater\s*resistant\b", query, re.I)
            )
            if found_key == "water_resistance_rating":
                rating_str = str(found_val).strip().upper()
                is_full_wp = rating_str in ("IPX7", "IPX8", "IP67", "IP68")
                if asking_waterproof and not is_full_wp:
                    return AttributeCheckResult(
                        key=found_key,
                        present=False,
                        value=found_val,
                        answer_boolean=None,
                        explanation=f"The catalogue lists a {rating_str} water-resistance rating, but full waterproofing is not confirmed.",
                    )
                return AttributeCheckResult(
                    key=found_key,
                    present=True,
                    value=found_val,
                    answer_boolean=True,
                    explanation=f"Yes, it has a {rating_str} {'waterproof' if is_full_wp else 'water-resistance'} rating.",
                )
            ans_bool = bool(found_val)
            if asking_waterproof and ans_bool:
                return AttributeCheckResult(
                    key=found_key,
                    present=False,
                    value=found_val,
                    answer_boolean=None,
                    explanation="The catalogue confirms it is water-resistant, but full waterproofing is not specified.",
                )
            return AttributeCheckResult(
                key=found_key,
                present=True,
                value=found_val,
                answer_boolean=ans_bool,
                explanation="Yes, it is water-resistant." if ans_bool else "No, the catalogue marks it as not water-resistant.",
            )

        if mode == "bluetooth":
            m_ver = re.search(r"\bbluetooth\s*(?:version\s*)?(v?\d+\.\d+)\b", query, re.I)
            req_ver = m_ver.group(1).lstrip("vV") if m_ver else None
            if found_key == "bluetooth_version":
                actual_ver = str(found_val).strip().lstrip("vV")
                if req_ver:
                    matches_ver = actual_ver == req_ver
                    return AttributeCheckResult(
                        key="bluetooth_version",
                        present=True,
                        value=found_val,
                        answer_boolean=matches_ver,
                        explanation=(
                            f"Yes, Bluetooth {found_val} is verified in the catalogue."
                            if matches_ver
                            else f"No, the catalogue specifies Bluetooth {found_val} (not Bluetooth {req_ver})."
                        ),
                    )
                return AttributeCheckResult(
                    key="bluetooth_version",
                    present=True,
                    value=found_val,
                    answer_boolean=True,
                    explanation=f"Yes, Bluetooth {found_val}.",
                )
            if found_key == "connectivity":
                is_bt = str(found_val).strip().lower() == "bluetooth"
                if req_ver and is_bt:
                    return AttributeCheckResult(
                        key="bluetooth_version",
                        present=False,
                        value=None,
                        explanation=f"Connectivity is Bluetooth, but exact Bluetooth {req_ver} version is not specified in the catalogue.",
                    )
                return AttributeCheckResult(
                    key="connectivity",
                    present=True,
                    value=found_val,
                    answer_boolean=is_bt,
                    explanation=f"Yes, connectivity is {found_val}." if is_bt else f"No, connectivity is {found_val}.",
                )
            return AttributeCheckResult(
                key=found_key,
                present=True,
                value=found_val,
                answer_boolean=True,
                explanation=f"Yes, Bluetooth {found_val}.",
            )

        if mode == "laptop_fit":
            m_in = re.search(r"(\d+(?:\.\d+)?)\s*inch", query, re.I)
            if found_key == "fits_laptop_upto_in":
                req_in = float(m_in.group(1)) if m_in else None
                if req_in is not None:
                    fits = float(found_val) >= req_in
                    return AttributeCheckResult(
                        key="fits_laptop_upto_in",
                        present=True,
                        value=found_val,
                        answer_boolean=fits,
                        explanation=f"{'Yes' if fits else 'No'}, it fits laptops up to {found_val} inches.",
                    )
                return AttributeCheckResult(
                    key="fits_laptop_upto_in",
                    present=True,
                    value=found_val,
                    explanation=f"Fits laptops up to {found_val} inches.",
                )
            if found_key == "laptop_compartment":
                if found_val is False:
                    return AttributeCheckResult(
                        key="laptop_compartment",
                        present=True,
                        value=False,
                        answer_boolean=False,
                        explanation="No, it does not have a laptop compartment.",
                    )
                if m_in:
                    # Has a compartment, but max inch size is not specified
                    return AttributeCheckResult(
                        key="fits_laptop_upto_in",
                        present=False,
                        value=None,
                        explanation="It has a laptop compartment, but the catalogue does not specify maximum laptop size in inches.",
                    )
                return AttributeCheckResult(
                    key="laptop_compartment",
                    present=True,
                    value=True,
                    answer_boolean=True,
                    explanation="Yes, it has a laptop compartment.",
                )

        if mode == "care":
            low_q = query.lower()
            if found_key == "care":
                care_str = str(found_val).lower()
                if "washing machine" in low_q or "machine wash" in low_q:
                    ok = "machine" in care_str
                    return AttributeCheckResult(
                        key="care",
                        present=True,
                        value=found_val,
                        answer_boolean=ok,
                        explanation=f"{'Yes' if ok else 'No'}, care instruction is {found_val}.",
                    )
                if "ghar pe" in low_q or "home" in low_q:
                    ok = ("machine" in care_str) or ("hand" in care_str)
                    return AttributeCheckResult(
                        key="care",
                        present=True,
                        value=found_val,
                        answer_boolean=ok,
                        explanation=f"{'Yes' if ok else 'No'}, care instruction is {found_val}.",
                    )
                return AttributeCheckResult(
                    key="care",
                    present=True,
                    value=found_val,
                    explanation=f"Care instruction: {found_val}.",
                )
            if found_key == "washable":
                ans_bool = bool(found_val)
                return AttributeCheckResult(
                    key="washable",
                    present=True,
                    value=found_val,
                    answer_boolean=ans_bool,
                    explanation="Yes, it is washable." if ans_bool else "No, it is not washable.",
                )

        if mode == "sizes":
            sizes_list = found_val if isinstance(found_val, list) else [found_val]
            norm_sizes = {str(s).upper(): str(s) for s in sizes_list}
            # Extract requested age or size
            m_age = re.search(r"(\d+\s*-\s*\d+)\s*(?:saal|year|years|y)\b", query, re.I)
            m_size = re.search(r"\b(XS|S|M|L|XL|XXL|UK\s*\d+)\b", query, re.I)
            requested = None
            if m_age:
                requested = re.sub(r"\s+", "", m_age.group(1)).upper() + "Y"
            elif m_size:
                requested = re.sub(r"\s+", " ", m_size.group(1)).upper()
            if requested:
                has_sz = requested in norm_sizes
                return AttributeCheckResult(
                    key="sizes",
                    present=True,
                    value=sizes_list,
                    answer_boolean=has_sz,
                    explanation=f"{'Yes' if has_sz else 'No'}, available sizes are {', '.join(str(x) for x in sizes_list)}.",
                )
            return AttributeCheckResult(
                key="sizes",
                present=True,
                value=sizes_list,
                explanation=f"Available sizes: {', '.join(str(x) for x in sizes_list)}.",
            )

        if mode == "wireless":
            if found_key == "wireless":
                ans_bool = bool(found_val)
                return AttributeCheckResult(
                    key="wireless",
                    present=True,
                    value=found_val,
                    answer_boolean=ans_bool,
                    explanation=(
                        "Yes, this product supports wireless connectivity."
                        if ans_bool
                        else "No, this product does not support wireless connectivity."
                    ),
                )
            if found_key == "connectivity":
                is_wl = str(found_val).strip().lower() in ("wireless", "bluetooth")
                return AttributeCheckResult(
                    key="connectivity",
                    present=True,
                    value=found_val,
                    answer_boolean=is_wl,
                    explanation=(
                        f"Yes, connectivity is {found_val} (wireless)."
                        if is_wl
                        else f"No, this product does not support wireless connectivity (connectivity is {found_val})."
                    ),
                )
            return AttributeCheckResult(
                key=found_key,
                present=True,
                value=found_val,
                answer_boolean=True,
                explanation=f"Yes, supports Bluetooth {found_val} wireless connectivity.",
            )

        if mode == "bool":
            ans_bool = bool(found_val)
            label = KNOWN_ATTRIBUTE_KEYS.get(found_key, found_key)
            return AttributeCheckResult(
                key=found_key,
                present=True,
                value=found_val,
                answer_boolean=ans_bool,
                explanation=f"Yes, {label.lower()} is true." if ans_bool else f"No, {label.lower()} is false (explicitly marked No in the catalogue).",
            )

        label = KNOWN_ATTRIBUTE_KEYS.get(found_key, TOP_LEVEL_FIELDS.get(found_key, found_key))
        return AttributeCheckResult(
            key=found_key,
            present=True,
            value=found_val,
            explanation=f"{label}: {found_val}.",
        )
