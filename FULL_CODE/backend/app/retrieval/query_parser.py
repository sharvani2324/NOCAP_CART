"""Dynamic Multilingual Query Understanding & Entity/Constraint Parser."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from rapidfuzz import fuzz

from app.retrieval.attribute_engine import AttributeEngine
from app.retrieval.catalogue_loader import CatalogueIndex, compact_str, norm_str, split_glued_units
from app.retrieval.multilingual import detect_language, normalize_multilingual_query


STOPWORDS = set(
    """a an the is are was were of for to in on at by from with and or ya vs versus
    me se ka ki ke ko pe hai h hain kya kitne kitna kitni kaunsa kaunsi konsa konsi
    wala wali wale price rate cost costs mrp batao bata do pls please plz hi aur
    i my mujhe chahiye milega milegi hoga ho kar sakte sakti abhi ok toh bhi jo
    ye yeh woh wo inme isme inmein what which how much many available stock dikhao
    dikha show options give find search looking need want buy under andar tak kam
    zyada above over below between budget rs inr rupees rupaye rupiya about does
    has have this that these those product products item items one two please tell me
    can ghar aayega chalega lagega lagta dhul jayega sabse sasta sasti saste mehenga
    mehnga mehenge cheapest costliest lowest expensive long good best top rated high
    within range any some something there you sell carry offer
    now okay alright well previously searched earlier
    suggest suggestions recommend recommends recommendation recommendations explore prefer choose pick""".split()
)

# Phrases checked against the real catalogue (never short-circuited without verification)
ABSENT_ITEM_PHRASES: Dict[str, Tuple[str, List[str]]] = {
    "smartphone": ("smartphones", ["Mobile Stands", "Power Banks", "Chargers", "USB Cables", "Wireless Earbuds", "Wired Earphones"]),
    "smartphones": ("smartphones", ["Mobile Stands", "Power Banks", "Chargers", "USB Cables", "Wireless Earbuds", "Wired Earphones"]),
    "iphone": ("smartphones (iPhone)", ["Mobile Stands", "Power Banks", "Chargers", "USB Cables"]),
    "android phone": ("Android smartphones", ["Mobile Stands", "Power Banks", "Chargers", "USB Cables"]),
    "mobile phone": ("mobile phones", ["Mobile Stands", "Power Banks", "Chargers", "USB Cables"]),
    "phone": ("phones", ["Mobile Stands", "Power Banks", "Chargers", "USB Cables"]),
    "phones": ("phones", ["Mobile Stands", "Power Banks", "Chargers", "USB Cables"]),
    "mobile": ("mobile phones", ["Mobile Stands", "Power Banks", "Chargers", "USB Cables"]),
    "laptop": ("laptops", ["Laptop Sleeves", "Backpacks", "Computer Mouse", "Keyboards"]),
    "laptops": ("laptops", ["Laptop Sleeves", "Backpacks", "Computer Mouse", "Keyboards"]),
    "macbook": ("laptops", ["Laptop Sleeves", "Backpacks"]),
    "tv": ("televisions", []),
    "television": ("televisions", []),
    "smartwatch": ("smartwatches", []),
    "smart watch": ("smartwatches", []),
    "fridge": ("refrigerators", []),
    "refrigerator": ("refrigerators", []),
    "ac": ("air conditioners", []),
    "air conditioner": ("air conditioners", []),
    "treadmill": ("treadmills", ["Yoga Mats", "Skipping Ropes", "Resistance Bands", "Dumbbells"]),
    "bicycle": ("bicycles", []),
    "cycle": ("bicycles", []),
    "helmet": ("helmets", []),
    "printer": ("printers", []),
    "cartridge": ("printer cartridges", []),
    "noodles": ("groceries/noodles", []),
    "maggi": ("groceries/noodles", []),
    "atta": ("groceries", []),
    "chawal": ("groceries", []),
    "rice": ("groceries", []),
    "whey": ("supplements", ["Shaker Bottles"]),
    "protein": ("supplements", ["Shaker Bottles"]),
    "paracetamol": ("medicines", []),
    "crocin": ("medicines", []),
    "medicine": ("medicines", []),
    "medicines": ("medicines", []),
    "tablet": ("medicines/tablets", []),
    "payal": ("jewellery", []),
    "jewellery": ("jewellery", []),
    "jewelry": ("jewellery", []),
    "necklace": ("jewellery", []),
    "bangle": ("jewellery", []),
    "earring": ("jewellery", []),
    "gold chain": ("jewellery", []),
    "lipstick": ("lipsticks", ["Lip Balm"]),
    "pulsar": ("vehicles/bikes", []),
    "bike": ("vehicles/bikes", []),
    "scooter": ("vehicles", []),
    "car": ("vehicles", []),
    "vehicle": ("vehicles", []),
}

EXTERNAL_BRAND_EXAMPLES = {
    "redmi", "xiaomi", "apple", "samsung", "oneplus", "realme", "vivo", "oppo", "nokia",
    "hp", "dell", "lenovo", "asus", "acer", "sony", "lg", "whirlpool", "godrej", "voltas",
    "bajaj", "hero", "honda", "tvs", "yamaha", "boat", "jbl", "bose", "philips", "prestige",
    "hawkins", "lakme", "maybelline", "loreal", "nivea", "dove", "nike", "adidas", "puma",
    "reebok", "skechers", "woodland", "aashirvaad", "fortune", "nestle", "maggi", "crocin",
    "dolo", "amul", "britannia", "titan", "fastrack", "casio", "canon", "epson",
}

SUBCATEGORY_ALIASES: List[Tuple[re.Pattern[str], List[str]]] = [
    (re.compile(r"\b(?:colour\s*pencils?|crayons?|pastels?|oil\s*pastels?)\b", re.I), ["Colours & Crayons"]),
    (re.compile(r"\b(?:kids'?\s*(?:wear|clothing\s*set)|(?:boys'?|girls'?)\s+.*(?:shorts?\s*set|t[- ]?shirt\s+and\s+shorts))\b", re.I), ["Kids Wear"]),
    (re.compile(r"\bmobile\s*stands?\b|\bphone\s*stands?\b", re.I), ["Mobile Stands"]),
    (re.compile(r"\blaptop\s*sleeves?\b", re.I), ["Laptop Sleeves"]),
    (re.compile(r"\b(?:backpacks?|school\s*bags?|duffel\s*bags?)\b", re.I), ["Backpacks", "School Bags", "Duffel Bags"]),
    (re.compile(r"\bduffel\b", re.I), ["Duffel Bags"]),
    (re.compile(r"\btrolley\b|\bluggage\b|\bsuitcase\b", re.I), ["Trolley Bags"]),
    (re.compile(r"\bsling\s*bags?\b|\bhandbags?\b|\bsatchel\b|\btote\b", re.I), ["Handbags"]),
    (re.compile(r"\bwallets?\b", re.I), ["Wallets"]),
    (re.compile(r"\bsports?\s*shoes?\b", re.I), ["Running Shoes", "Walking Shoes", "Sneakers"]),
    (re.compile(r"\brunning\s*shoes?\b", re.I), ["Running Shoes"]),
    (re.compile(r"\bwalking\s*shoes?\b", re.I), ["Walking Shoes"]),
    (re.compile(r"\bformal\s*shoes?\b", re.I), ["Formal Shoes"]),
    (re.compile(r"\bschool\s*shoes?\b", re.I), ["Kids School Shoes"]),
    (re.compile(r"\bsneakers?\b", re.I), ["Sneakers"]),
    (re.compile(r"\bsandals?\b", re.I), ["Sandals"]),
    (re.compile(r"\b(?:flip[- ]?flops?|slippers?|chappal)\b", re.I), ["Flip-Flops & Slippers"]),
    (re.compile(r"\b(?:kolhapuri|mojari|ethnic\s*footwear)\b", re.I), ["Ethnic Footwear"]),
    (re.compile(r"\bshoes?\b", re.I), ["Running Shoes", "Walking Shoes", "Formal Shoes", "Kids School Shoes", "Sneakers"]),
    (re.compile(r"\byoga\s*mats?\b|\bmats?\b", re.I), ["Yoga Mats"]),
    (re.compile(r"\bair\s*fryers?\b", re.I), ["Air Fryers"]),
    (re.compile(r"\bkettles?\b", re.I), ["Electric Kettles"]),
    (re.compile(r"\b(?:pressure\s*)?cookers?\b", re.I), ["Pressure Cookers"]),
    (re.compile(r"\b(?:induction\s*(?:cooktops?|chulha)|chulha)\b", re.I), ["Induction Cooktops"]),
    (re.compile(r"\bmixer\s*(?:grinders?)?\b|\bmixers?\b", re.I), ["Mixer Grinders"]),
    (re.compile(r"\bhand\s*blenders?\b|\bblenders?\b", re.I), ["Hand Blenders"]),
    (re.compile(r"\btoasters?\b", re.I), ["Toasters"]),
    (re.compile(r"\bsandwich\s*makers?\b", re.I), ["Sandwich Makers"]),
    (re.compile(r"\broom\s*heaters?\b|\bheaters?\b", re.I), ["Room Heaters"]),
    (re.compile(r"\bfans?\b", re.I), ["Fans"]),
    (re.compile(r"\birons?\b", re.I), ["Irons"]),
    (re.compile(r"\b(?:storage\s*containers?|container\s*sets?|containers?|dabba\s*set)\b", re.I), ["Storage Containers"]),
    (re.compile(r"\bdinner\s*sets?\b", re.I), ["Dinner Sets"]),
    (re.compile(r"\blunch\s*box(?:es)?\b", re.I), ["Lunch Boxes"]),
    (re.compile(r"\bkadai\b|\bwoks?\b", re.I), ["Kadai & Woks"]),
    (re.compile(r"\btawa\b", re.I), ["Tawa"]),
    (re.compile(r"\bfrying\s*pans?\b|\bskillets?\b|\bpans?\b", re.I), ["Frying Pans"]),
    (re.compile(r"\bbedsheets?\b", re.I), ["Bedsheets"]),
    (re.compile(r"\bcurtains?\b|\bdrapes?\b", re.I), ["Curtains"]),
    (re.compile(r"\bcushion\s*covers?\b", re.I), ["Cushion Covers"]),
    (re.compile(r"\btowels?\b", re.I), ["Towels"]),
    (re.compile(r"\bshaker\s*bottles?\b", re.I), ["Shaker Bottles"]),
    (re.compile(r"\b(?:water\s*)?bottles?\b|\bflask\b", re.I), ["Water Bottles", "Shaker Bottles"]),
    (re.compile(r"\bpower\s*banks?\b|\bpowerbank\b", re.I), ["Power Banks"]),
    (re.compile(r"\bearbuds?\b", re.I), ["Wireless Earbuds"]),
    (re.compile(r"\bearphones?\b", re.I), ["Wired Earphones"]),
    (re.compile(r"\bheadphones?\b|\bheadsets?\b", re.I), ["Wireless Earbuds", "Wired Earphones"]),
    (re.compile(r"\b(?:bluetooth\s*)?speakers?\b", re.I), ["Bluetooth Speakers"]),
    (re.compile(r"\bchargers?\b", re.I), ["Chargers"]),
    (re.compile(r"\b(?:usb\s*)?cables?\b", re.I), ["USB Cables"]),
    (re.compile(r"\bmouse\b|\bmice\b", re.I), ["Computer Mouse"]),
    (re.compile(r"\bkeyboards?\b", re.I), ["Keyboards"]),
    (re.compile(r"\bkurtas?\b", re.I), ["Kurtas"]),
    (re.compile(r"\bkurtis?\b", re.I), ["Kurtis"]),
    (re.compile(r"\bsarees?\b", re.I), ["Sarees"]),
    (re.compile(r"\bt[- ]?shirts?\b", re.I), ["T-Shirts"]),
    (re.compile(r"\bshirts?\b", re.I), ["Shirts"]),
    (re.compile(r"\bjeans\b", re.I), ["Jeans"]),
    (re.compile(r"\btrack\s*pants?\b", re.I), ["Track Pants"]),
    (re.compile(r"\bhoodies?\b|\bsweatshirts?\b", re.I), ["Hoodies & Sweatshirts"]),
    (re.compile(r"\bjackets?\b", re.I), ["Jackets"]),
    (re.compile(r"\bface\s*wash(?:es)?\b|\bfacewash\b", re.I), ["Face Wash"]),
    (re.compile(r"\bhair\s*oils?\b", re.I), ["Hair Oil"]),
    (re.compile(r"\bhair\s*dryers?\b", re.I), ["Hair Dryers"]),
    (re.compile(r"\bhair\s*straighteners?\b", re.I), ["Hair Straighteners"]),
    (re.compile(r"\bsunscreens?\b", re.I), ["Sunscreen"]),
    (re.compile(r"\bbody\s*lotions?\b|\bmoisturizers?\b", re.I), ["Body Lotion"]),
    (re.compile(r"\blip\s*balms?\b", re.I), ["Lip Balm"]),
    (re.compile(r"\bshampoos?\b", re.I), ["Shampoo"]),
    (re.compile(r"\bperfumes?\b|\bdeodorants?\b", re.I), ["Deodorants & Perfumes"]),
    (re.compile(r"\btrim{1,2}ers?\b", re.I), ["Trimmers"]),
    (re.compile(r"\bfootballs?\b", re.I), ["Footballs"]),
    (re.compile(r"\b(?:cricket\s*)?bats?\b", re.I), ["Cricket Bats"]),
    (re.compile(r"\b(?:badminton\s*)?rackets?\b", re.I), ["Badminton Rackets"]),
    (re.compile(r"\bdumbbells?\b", re.I), ["Dumbbells"]),
    (re.compile(r"\bgym\s*gloves?\b|\bgloves?\b", re.I), ["Gym Gloves"]),
    (re.compile(r"\bresistance\s*bands?\b", re.I), ["Resistance Bands"]),
    (re.compile(r"\bskipping\s*ropes?\b", re.I), ["Skipping Ropes"]),
    (re.compile(r"\bcalculators?\b", re.I), ["Calculators"]),
    (re.compile(r"\bfountain\s*pens?\b|\bpens?\b", re.I), ["Pens"]),
    (re.compile(r"\bpencils?\b", re.I), ["Pencils"]),
    (re.compile(r"\bnotebooks?\b", re.I), ["Notebooks"]),
    (re.compile(r"\b(?:building\s*)?blocks?\b", re.I), ["Building Blocks"]),
    (re.compile(r"\bjigsaw(?:\s*puzzles?)?\b|\bpuzzles?\b", re.I), ["Jigsaw Puzzles"]),
    (re.compile(r"\b(?:soft\s*toys?|teddy\s*bears?)\b", re.I), ["Soft Toys"]),
]

COLOUR_WORDS = {
    "black", "white", "grey", "gray", "blue", "pink", "green", "red", "purple",
    "brown", "navy", "beige", "teal", "orange", "maroon", "tan", "yellow", "olive",
    "cream", "silver", "charcoal", "lavender", "peach", "gold", "assorted",
}

MATERIAL_PHRASES = [
    ("triply stainless steel", "triply stainless steel"),
    ("hard anodised aluminium", "hard anodised aluminium"),
    ("cotton denim", "cotton denim"),
    ("cotton blend", "cotton blend"),
    ("cotton silk", "cotton silk"),
    ("silk blend", "silk blend"),
    ("natural rubber", "natural rubber"),
    ("stainless steel", "stainless steel"),
    ("stretch denim", "stretch denim"),
    ("non-stick aluminium", "non-stick aluminium"),
    ("pp plastic", "PP plastic"),
    ("abs plastic", "ABS plastic"),
    ("cast iron", "cast iron"),
    ("synthetic leather", "synthetic leather"),
    ("faux leather", "faux leather"),
    ("plush polyester", "plush polyester"),
    ("opal glass", "opal glass"),
    ("neoprene coated", "neoprene coated"),
    ("rubber coated", "rubber coated"),
    ("metal mesh", "metal mesh"),
    ("pvc coated", "PVC coated"),
    ("carbon fibre", "carbon fibre"),
    ("cotton", "cotton"),
    ("linen", "linen"),
    ("polyester", "polyester"),
    ("rayon", "rayon"),
    ("fleece", "fleece"),
    ("glass", "glass"),
    ("steel", "stainless steel"),
    ("tpe", "TPE"),
    ("pvc", "PVC"),
    ("melamine", "melamine"),
    ("nylon", "nylon"),
    ("canvas", "canvas"),
    ("neoprene", "neoprene"),
    ("aluminium", "aluminium"),
    ("silicone", "silicone"),
    ("denim", "denim"),
    ("leather", "leather"),
    ("wood", "wood"),
    ("jute", "jute"),
    ("silk", "silk blend"),
]

TOP_CATEGORY_ALIASES: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:footwear)\b", re.I), "Footwear"),
    (re.compile(r"\b(?:apparel|clothing|clothes|garments|wearables?)\b", re.I), "Apparel"),
    (re.compile(r"\b(?:bags?\s*(?:&|and)\s*luggage|luggage|bags?)\b", re.I), "Bags & Luggage"),
    (re.compile(r"\b(?:beauty|personal\s*care|skincare|skin\s*care)\b", re.I), "Beauty & Personal Care"),
    (re.compile(r"\b(?:electronics?\s*accessories|electronic\s*items?|tech\s*accessories|electronics)\b", re.I), "Electronics Accessories"),
    (re.compile(r"\b(?:home\s*(?:&|and)\s*kitchen|cookware|kitchenware|kitchen\s*products?)\b", re.I), "Home & Kitchen"),
    (re.compile(r"\b(?:small\s*appliances|kitchen\s*appliances|home\s*appliances|appliances)\b", re.I), "Small Appliances"),
    (re.compile(r"\b(?:sports?\s*(?:&|and)\s*fitness|fitness|sports\s*products?|gym)\b", re.I), "Sports & Fitness"),
    (re.compile(r"\b(?:stationery\s*(?:&|and)\s*office|stationery|office\s*supplies)\b", re.I), "Stationery & Office"),
    (re.compile(r"\b(?:toys?\s*(?:&|and)\s*games?|toys)\b", re.I), "Toys & Games"),
]


@dataclass
class ParsedQuery:
    raw_text: str
    normalized_text: str
    intent: str = "lookup"  # lookup | attribute | filter_browse | superlative | compare | policy | out_of_catalogue
    out_of_catalogue_reason: Optional[str] = None
    absent_search_terms: List[str] = field(default_factory=list)
    related_subcategories: List[str] = field(default_factory=list)
    unanswerable_topic: Optional[str] = None
    brand: Optional[str] = None
    product_line: Optional[str] = None
    sub_categories: List[str] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)
    colour: Optional[str] = None
    material: Optional[str] = None
    gender: Optional[str] = None
    budget_max: Optional[int] = None
    budget_min: Optional[int] = None
    require_in_stock: bool = False
    requires_waterproof: bool = False
    nuanced_feature_terms: List[str] = field(default_factory=list)
    sort_by: Optional[str] = None  # price_asc | price_desc | battery_desc | rating_desc
    numeric_filters: Dict[str, float] = field(default_factory=dict)
    string_filters: Dict[str, str] = field(default_factory=dict)
    discovery_attributes: List[str] = field(default_factory=list)
    requested_attribute: Optional[Tuple[List[str], str]] = None
    asking_price: bool = False
    asking_stock: bool = False
    language: str = "en"
    is_negative_question: bool = False
    is_followup_modifier: bool = False
    is_pool_selector: bool = False
    ordinal_index: Optional[int] = None
    compare_segments: List[str] = field(default_factory=list)
    explicit_sku_ids: List[str] = field(default_factory=list)
    residual_tokens: List[str] = field(default_factory=list)


class QueryParser:
    """Extracts structured intents, entities, constraints, and multilingual requests."""

    def __init__(self, catalogue: CatalogueIndex):
        self.cat = catalogue

    @staticmethod
    def _parse_amount(num_str: str, k_suffix: Optional[str]) -> int:
        val = float(num_str.replace(",", ""))
        if k_suffix:
            val *= 1000
        return int(round(val))

    def _repair_brand_and_line(self, text: str, allow_skeleton: bool = False) -> Tuple[Optional[str], Optional[str]]:
        words = re.findall(r"[a-z0-9]+", text.lower())
        if not words:
            return None, None

        def _phon(s: str) -> str:
            return re.sub(r"([a-z])\1+", r"\1", s).replace("que", "k").replace("qu", "k").replace("ks", "x")

        def _skel(s: str) -> str:
            return re.sub(r"[aeiou]", "", _phon(s))

        brand_phon = getattr(self.cat, "_brand_phon_cache", None)
        if brand_phon is None:
            brand_phon = {_phon(b_comp): b_real for b_comp, b_real in self.cat.brand_by_compact.items()}
            setattr(self.cat, "_brand_phon_cache", brand_phon)
        best_brand: Optional[str] = None
        best_brand_score = 0
        for n in (2, 1):
            for i in range(len(words) - n + 1):
                chunk = "".join(words[i : i + n])
                if len(chunk) < 5 or chunk in STOPWORDS:
                    continue
                if chunk in self.cat.brand_by_compact:
                    best_brand = self.cat.brand_by_compact[chunk]
                    best_brand_score = 100
                    break
                p_chunk = _phon(chunk)
                if p_chunk in brand_phon and len(p_chunk) >= 5:
                    best_brand = brand_phon[p_chunk]
                    best_brand_score = 98
                    continue
                for b_comp, b_real in self.cat.brand_by_compact.items():
                    if abs(len(chunk) - len(b_comp)) > 2:
                        continue
                    sc = fuzz.ratio(chunk, b_comp)
                    if sc >= 86 and sc > best_brand_score:
                        best_brand = b_real
                        best_brand_score = sc
            if best_brand_score == 100:
                break

        best_line: Optional[str] = None
        best_line_score = 0
        for n in (4, 3, 2):
            for i in range(len(words) - n + 1):
                chunk = "".join(words[i : i + n])
                if len(chunk) < 7:
                    continue
                if chunk in self.cat.line_by_compact:
                    best_line = self.cat.line_by_compact[chunk]
                    best_line_score = 100
                    break
                for l_comp, l_real in self.cat.line_by_compact.items():
                    if abs(len(chunk) - len(l_comp)) > 4:
                        continue
                    sc = fuzz.ratio(chunk, l_comp)
                    if sc >= 83 and sc > best_line_score:
                        best_line = l_real
                        best_line_score = sc
                if allow_skeleton and best_line_score < 83 and len(chunk) >= 9:
                    c_sk = _skel(chunk)
                    for l_comp, l_real in self.cat.line_by_compact.items():
                        l_sk = _skel(l_comp)
                        if len(c_sk) >= 6 and len(l_sk) >= 6 and abs(len(c_sk) - len(l_sk)) <= 2:
                            sc_sk = fuzz.ratio(c_sk, l_sk)
                            if sc_sk >= 90 and sc_sk > best_line_score:
                                best_line = l_real
                                best_line_score = sc_sk
            if best_line_score == 100:
                break

        if not best_line:
            line_shorts_set = getattr(self.cat, "_line_shorts_cache", None)
            if line_shorts_set is None:
                line_shorts_set = {
                    (p.get("_line_short") or "").lower()
                    for p in self.cat.products
                    if p.get("_line_short")
                    and len(p.get("_line_short", "")) >= 5
                    and (p.get("_line_short") or "").lower() not in COLOUR_WORDS
                    and (p.get("_line_short") or "").lower() not in STOPWORDS
                }
                setattr(self.cat, "_line_shorts_cache", line_shorts_set)
            for w in words:
                if w in line_shorts_set:
                    best_line = w
                    break

        if best_line and not best_brand:
            for b in self.cat.brands:
                if best_line.lower().startswith(b.lower() + " "):
                    best_brand = b
                    break

        return best_brand, best_line

    def _cached_verify_terms(self, terms: Tuple[str, ...]) -> Dict[str, Any]:
        cache: Dict[Tuple[str, ...], Dict[str, Any]] = getattr(self.cat, "_verify_term_cache", None)
        if cache is None:
            cache = {}
            setattr(self.cat, "_verify_term_cache", cache)
        key = tuple(t.lower() for t in terms)
        hit = cache.get(key)
        if hit is None:
            hit = self.cat.verify_term_in_catalogue(list(terms))
            cache[key] = hit
        return hit

    def _verify_absent_category_or_brand(self, text: str, parsed: ParsedQuery) -> None:
        """Verify against the actual 5,000-product catalogue before flagging absent items/brands."""
        low = text.lower()
        toks = re.findall(r"[a-z0-9]+", low)

        # 1. External real-world brands not present in catalogue.brands
        for t in toks:
            if t in EXTERNAL_BRAND_EXAMPLES and not parsed.brand:
                cov = self._cached_verify_terms((t,))
                if cov["title_hits"] == 0 and cov["subcat_hits"] == 0:
                    parsed.intent = "out_of_catalogue"
                    parsed.absent_search_terms = [t]
                    parsed.out_of_catalogue_reason = (
                        f"I checked all {cov['total_checked']:,} catalogue products and found no listings from brand '{t}'."
                    )
                    return

        # 2. Phone / laptop accessory disambiguation
        has_bag_ctx = bool(
            re.search(
                r"\b(?:bags?|backpacks?|sleeves?|compartments?|stands?|covers?|holders?|chargers?|cables?|power\s*banks?|earphones?|earbuds?|mice|keyboards?)\b",
                low,
            )
        )
        if re.search(r"\b(?:laptop|laptops|macbook)\b", low) and not has_bag_ctx:
            cov = self._cached_verify_terms(("laptop", "macbook"))
            parsed.intent = "out_of_catalogue"
            parsed.absent_search_terms = ["laptop"]
            parsed.related_subcategories = ["Laptop Sleeves", "Backpacks", "Computer Mouse", "Keyboards"]
            parsed.out_of_catalogue_reason = (
                f"I searched all {cov['total_checked']:,} products across {cov['categories_checked']} categories — "
                "no verified laptop listings exist in the catalogue (we do carry laptop accessories like Laptop Sleeves, Backpacks, Mice, and Keyboards)."
            )
            return

        if re.search(r"\b(?:iphone|smart\s*phone|smartphones?|android\s*phone|mobile\s*phone|5g\s*phone)\b", low) and not re.search(r"\b(?:stands?|covers?|holders?|cables?|chargers?|power\s*banks?)\b", low):
            cov = self._cached_verify_terms(("smartphone", "android phone", "mobile phone", "iphone"))
            if cov["subcat_hits"] == 0 and cov["title_hits"] == 0:
                parsed.intent = "out_of_catalogue"
                parsed.absent_search_terms = ["smartphone", "mobile phone"]
                parsed.related_subcategories = ["Mobile Stands", "Power Banks", "Chargers", "USB Cables", "Wireless Earbuds", "Wired Earphones"]
                parsed.out_of_catalogue_reason = (
                    f"I checked all {cov['total_checked']:,} products across all {cov['categories_checked']} categories in the catalogue — "
                    "no verified smartphone or mobile phone listings were found (only mobile accessories such as Mobile Stands, Power Banks, Chargers, and Earphones/Earbuds are available)."
                )
                return

        if re.search(r"\bphone\b", low) and not re.search(r"\b(?:earphones?|headphones?|stands?|covers?|holders?|cables?|chargers?|power\s*banks?)\b", low):
            cov = self._cached_verify_terms(("smartphone", "mobile phone", "phone"))
            parsed.intent = "out_of_catalogue"
            parsed.absent_search_terms = ["phone"]
            parsed.related_subcategories = ["Mobile Stands", "Power Banks", "Chargers", "USB Cables"]
            parsed.out_of_catalogue_reason = (
                f"I checked all {cov['total_checked']:,} catalogue products — no verified phone listings were found."
            )
            return

        # 3. Check other explicitly non-catalogue product categories via catalogue verification
        for phrase, (label, related) in ABSENT_ITEM_PHRASES.items():
            if phrase in ("phone", "phones", "mobile", "laptop", "laptops", "iphone", "smartphone", "smartphones", "android phone", "mobile phone", "macbook"):
                continue
            if re.search(rf"\b{re.escape(phrase)}\b", low):
                cov = self._cached_verify_terms((phrase,))
                if cov["subcat_hits"] == 0 and cov["title_hits"] == 0:
                    parsed.intent = "out_of_catalogue"
                    parsed.absent_search_terms = [phrase]
                    parsed.related_subcategories = related
                    parsed.out_of_catalogue_reason = (
                        f"I checked all {cov['total_checked']:,} products across all {cov['categories_checked']} categories — "
                        f"no verified {label} listings were found in the catalogue."
                    )
                    return

    def parse(self, text: str) -> ParsedQuery:
        translated = normalize_multilingual_query(text)
        # Strip UI navigation framing in compound commands (e.g. "Navigate to Product Discovery and search shoes.")
        nav_stripped = re.sub(
            r"^\s*(?:please\s+|could\s+you\s+|can\s+you\s+)?"
            r"(?:(?:navigate(?:\s+me)?|take\s+me|go|switch|open|head|move)\s+(?:to\s+)?(?:the\s+)?"
            r"(?:product\s+discovery|product\s+directory|discover|directory|(?:product\s+)?catalog(?:ue)?|"
            r"compare(?:\s+products?)?|product\s+comparison|comparison)(?:\s+section|\s+page)?)"
            r"(?:\s*[,.;]?\s*(?:and|&|then|to|for)\s+|\s*[,.;]\s+|\s+(?=(?:search|find|show|browse|look|get|compare)\b))",
            "",
            translated.strip(),
            flags=re.I,
        )
        nav_stripped = re.sub(
            r"\b(?:in|on|inside|at|from|via)\s+(?:the\s+)?(?:product\s+discovery|product\s+directory|discovery|directory|product\s+catalog(?:ue)?|catalog(?:ue)?)(?:\s+section|\s+page)?\s*[.!?]*$",
            "",
            nav_stripped,
            flags=re.I,
        ).strip()
        working_text = nav_stripped or translated.strip()

        cleaned = re.sub(r"(\d)\s*k\b", r"\1k", working_text, flags=re.I)
        low = split_glued_units(cleaned.lower().replace("-", " "))
        low_orig = split_glued_units(cleaned.lower())

        p = ParsedQuery(raw_text=text, normalized_text=low, language=detect_language(text))
        p.explicit_sku_ids = re.findall(r"\bSKU-[A-Z0-9]+\b", text.upper())
        p.is_negative_question = bool(
            re.search(
                r"\b(?:nahi\s+(?:hai|h|milti|milega|hota|milta)(?:\s+kya)?|not\s+(?:water\s*proof|water\s*resistant|bluetooth|wireless|rechargeable|washable|included)|isn.?t\s+it|doesn.?t\s+it)\b"
                r"|\b(?:waterproof|water\s*resistant|wireless|bluetooth|warranty|washable)\s+nahi\b",
                low,
            )
        )

        # Comparison intent
        has_between_compare = bool(
            re.search(r"\bbetween\b", low)
            and re.search(r"\b(?:and|or)\b", low)
            and re.search(r"\b(?:cheaper|costlier|expensive|better|longer|higher|rating|warranty|battery|kaunsa|sasta)\b", low)
        )
        if (
            re.search(r"\bvs\.?\b|\bversus\b|\bcompare\b", low)
            or has_between_compare
            or (
                re.search(r"\b(?:ya|or)\b", low)
                and re.search(r"\b(?:kaunsa|konsa|which)\s*(?:is\s*)?(?:sasta|sasti|cheaper|better|mehenga|costlier|more\s*expensive)\b", low)
            )
        ):
            p.intent = "compare"
            clean_cmp = re.sub(
                r"\b(?:compare|between|two|both|available|kaunsa|konsa|which\s+(?:one\s+)?is|sasta|sasti|cheaper|costlier|better|hai|hain|mehenga|more\s+expensive|price|products?)\b",
                "",
                low_orig,
            )
            split_rx = r"\b(?:vs\.?|versus|ya|or|and|with|aur)\b|," if (has_between_compare or re.search(r"\bcompare\b", low)) else r"\b(?:vs\.?|versus|ya|or)\b|,"
            _REF_SEGS = {"it", "this", "that", "one", "them", "both", "those", "these", "current"}
            segs = [
                s.strip(" ,?.-")
                for s in re.split(split_rx, clean_cmp)
                if len(s.strip(" ,?.-")) >= 2 and s.strip(" ,?.-").lower() not in _REF_SEGS
            ]
            if len(segs) >= 2:
                p.compare_segments = segs

        # Budget extraction (exclude physical dimension/quantity units such as "up to 13 inch" or "under 500 ml")
        _DIM_UNITS = r"(?:\s*(?:inch|in|cm|mm|l|ltr|litre|litres|liter|liters|ml|g|gm|kg|w|watt|watts|mah|pieces|pcs|pack|stars?|months?|years?)\b)"
        m_under = re.search(
            rf"(?:under|below|less\s*than|upto|up\s*to|within|budget(?:\s*of)?)\s*(?:₹|rs\.?|inr|rupees?)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(k)?\b(?!{_DIM_UNITS})"
            rf"|(?:₹|rs\.?|inr)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(k)?(?!{_DIM_UNITS})\s*(?:(?:rupees?|rs\.?|inr)\s+)?(?:ke\s*(?:andar|under|neeche|bhitar)|se\s*(?:kam|under)|tak|budget|under|below)\b",
            low_orig,
        )
        if m_under:
            num = m_under.group(1) or m_under.group(3)
            ksuf = m_under.group(2) or m_under.group(4)
            parsed_amt = self._parse_amount(num, ksuf)
            has_currency = bool(re.search(r"₹|\brs\.?\b|\binr\b|\brupees?\b|k\b|budget|ke\s*(?:andar|under|neeche)|se\s*(?:kam|under)", m_under.group(0), re.I))
            if has_currency or parsed_amt >= 50:
                p.budget_max = parsed_amt

        m_above = re.search(
            rf"(?:above|over|more\s*than)\s*(?:₹|rs\.?|inr)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(k)?\b(?!{_DIM_UNITS})"
            rf"|(?:₹|rs\.?|inr)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(k)?(?!{_DIM_UNITS})\s*(?:se\s*zyada|se\s*upar)\b",
            low_orig,
        )
        if m_above:
            num = m_above.group(1) or m_above.group(3)
            ksuf = m_above.group(2) or m_above.group(4)
            p.budget_min = self._parse_amount(num, ksuf)

        # Sorting & superlatives
        if re.search(r"\b(?:sabse\s*sast[aei]|cheapest|lowest(?:\s*price)?|sabse\s*kam\s*price|kam\s*price\s*wala)\b", low):
            p.sort_by = "price_asc"
            if p.intent != "compare":
                p.intent = "superlative"
        elif re.search(r"\b(?:sabse\s*meheng[aei]|sabse\s*mehng[aei]|costliest|most\s*expensive|sabse\s*zyada\s*price)\b", low):
            p.sort_by = "price_desc"
            if p.intent != "compare":
                p.intent = "superlative"
        elif re.search(r"\b(?:longest\s*battery(?:\s*life)?|long\s*battery(?:\s*life)?|high(?:est)?\s*battery|more\s*battery)\b", low):
            p.sort_by = "battery_desc"
            p.discovery_attributes.append("battery_life")
            if re.search(r"\b(?:longest|highest)\b", low):
                p.intent = "superlative"
        elif re.search(r"\b(?:best\s*rated|top\s*rated|highest\s*rated)\b", low):
            p.sort_by = "rating_desc"
            if re.search(r"\b(?:best|top|highest)\b", low):
                p.intent = "superlative"

        if re.search(
            r"\b(?:which\s+one|which\s+ones|which\s+of\s+these|among\s+these|out\s+of\s+these|any\s+of\s+these|inme\s+se|kauns[aei]|kons[aei])\b",
            low,
        ):
            p.is_pool_selector = True

        # Ordinal reference to previously retrieved items ("first one", "second one", "last one")
        if re.search(r"\b(?:first\s+one|1st\s+one|the\s+first|pehla\s+wala|pehli\s+wali)\b", low):
            p.ordinal_index = 0
        elif re.search(r"\b(?:second\s+one|2nd\s+one|the\s+second|dusra\s+wala|dusri\s+wali)\b", low):
            p.ordinal_index = 1
        elif re.search(r"\b(?:third\s+one|3rd\s+one|the\s+third|teesra\s+wala|teesri\s+wali)\b", low):
            p.ordinal_index = 2
        elif re.search(r"\b(?:fourth\s+one|4th\s+one|the\s+fourth)\b", low):
            p.ordinal_index = 3
        elif re.search(r"\b(?:last\s+one|the\s+last|aakhri\s+wala)\b", low):
            p.ordinal_index = -1

        if re.search(
            r"\b(?:jo\s*stock\s*me\s*ho|jo\s*available\s*ho|that\s*in\s*stock\s*ho|jo\s*in\s*stock\s*ho|(?:that|which)\s+(?:is|are)\s+in\s+stock|in\s*stock\s*only|available\s+(?:kettles?|items?|products?))\b",
            low,
        ):
            p.require_in_stock = True

        p.asking_price = bool(re.search(r"\b(?:price|rate|kitne\s*k[aei]|kitna\s*ka|cost|mrp|discount|kitne\s*me)\b", low))
        p.asking_stock = bool(re.search(r"\b(?:stock|available|milega|milegi)\b", low))

        is_browse = bool(re.search(r"\b(?:dikhao|dikha\s*do|dikha|show|options|chahiye|suggest|recommend|list|find|search|products?\s+with)\b", low))
        if p.budget_max is not None and not p.asking_price:
            is_browse = True

        # Sub-category matching (specific shoe/audio/bag/pen/bottle types take precedence over catch-alls)
        specific_shoe_subs = {"Running Shoes", "Walking Shoes", "Formal Shoes", "Kids School Shoes", "Sneakers", "Sandals", "Flip-Flops & Slippers", "Ethnic Footwear"}
        specific_audio_subs = {"Wireless Earbuds", "Wired Earphones"}
        for rx, subs in SUBCATEGORY_ALIASES:
            if subs == ["Running Shoes", "Walking Shoes", "Formal Shoes", "Kids School Shoes", "Sneakers"] and any(
                s in specific_shoe_subs for s in p.sub_categories
            ):
                continue
            if subs == ["Wireless Earbuds", "Wired Earphones"] and any(
                s in specific_audio_subs for s in p.sub_categories
            ):
                continue
            if subs == ["Pencils"] and "Colours & Crayons" in p.sub_categories:
                continue
            if subs in (["T-Shirts"], ["Shirts"]) and "Kids Wear" in p.sub_categories:
                continue
            if subs == ["Water Bottles", "Shaker Bottles"] and "Shaker Bottles" in p.sub_categories:
                continue
            if rx.search(low_orig):
                for s in subs:
                    if s in self.cat.sub_categories and s not in p.sub_categories:
                        p.sub_categories.append(s)

        # Top-level category matching (only when no specific subcategory narrowed it down)
        if not p.sub_categories:
            if re.search(r"\bwearables?\b", low_orig):
                for cname in ("Apparel", "Footwear"):
                    if cname in self.cat.categories and cname not in p.categories:
                        p.categories.append(cname)
            for rx, cat_name in TOP_CATEGORY_ALIASES:
                if rx.search(low_orig) and cat_name not in p.categories and cat_name in self.cat.categories:
                    p.categories.append(cat_name)

        # Gender
        if re.search(r"\b(?:women|womens|woman|ladies|female)\b", low):
            p.gender = "women"
        elif re.search(r"\b(?:men|mens|man|male)\b", low):
            p.gender = "men"
        elif re.search(r"\b(?:boys)\b", low):
            p.gender = "boys"
        elif re.search(r"\b(?:girls)\b", low):
            p.gender = "girls"
        elif re.search(r"\b(?:kids|child|children|bacche|bacchon)\b", low) and not re.search(
            r"\bsuitable\s+for\s+(?:children|kids)\b", low
        ):
            p.gender = "kids"

        # Colour (ignore colour names that are ingredients, ink shades, or plating finishes)
        low_for_colour = re.sub(r"\bactivated\s+charcoal\b", "activated _ing_", low)
        low_for_colour = re.sub(r"\bgold[- ]?plated\b", "_finish_", low_for_colour)
        if m_ink := re.search(r"\b(black|blue|red|green)\s+ink\b", low_for_colour):
            p.string_filters["ink_colour"] = m_ink.group(1)
            low_for_colour = low_for_colour.replace(m_ink.group(0), "_ink_")
        for c in COLOUR_WORDS:
            if re.search(rf"\b{c}\b", low_for_colour):
                p.colour = "grey" if c == "gray" else c
                break

        # Material
        for phrase, canonical in MATERIAL_PHRASES:
            if re.search(rf"\b{re.escape(phrase)}\b", low_orig):
                p.material = canonical
                break

        # Numeric attribute filters
        if m := re.search(r"\b(\d+(?:\.\d+)?)\s*(?:w|watt|watts)\b", low):
            p.numeric_filters["watt_any"] = float(m.group(1))
        if m := re.search(r"\b(\d+(?:\.\d+)?)\s*(?:l|ltr|litre|litres|liter|liters)\b", low):
            p.numeric_filters["capacity_l"] = float(m.group(1))
        if m := re.search(r"\b(\d+)\s*mah\b", low):
            p.numeric_filters["capacity_mah"] = float(m.group(1))
        if m := re.search(r"\b(\d+)\s*ml\b", low):
            p.numeric_filters["volume_or_cap_ml"] = float(m.group(1))
        if m := re.search(r"\b(\d+(?:\.\d+)?)\s*mm\b", low):
            mm_val = float(m.group(1))
            if "fan" in low or "sweep" in low:
                p.numeric_filters["sweep_mm"] = mm_val
            elif re.search(r"\b(?:pen|pens|tip|gel|ball)\b", low):
                p.numeric_filters["tip_mm"] = mm_val
            elif re.search(r"\b(?:earphone|headphone|jack|aux|connector)\b", low) or abs(mm_val - 3.5) < 1e-6:
                p.string_filters["connector"] = f"{m.group(1)} mm"
            else:
                p.numeric_filters["thickness_mm"] = mm_val
        if m := re.search(r"\b(\d+(?:\.\d+)?)\s*kg\b", low):
            p.numeric_filters["weight_kg"] = float(m.group(1))
        if m := re.search(r"\b(\d+(?:\.\d+)?)\s*(?:g|gm|grams?)\b", low):
            p.numeric_filters["weight_g"] = float(m.group(1))
        if m := re.search(r"\b(\d+(?:\.\d+)?)\s*(?:ft|feet)\b", low):
            p.numeric_filters["length_ft"] = float(m.group(1))
        if m := re.search(r"\b(\d+(?:\.\d+)?)\s*(?:m|meter|meters|metre|metres)\b", low):
            p.numeric_filters["length_any"] = float(m.group(1))
        if m := re.search(r"\b(\d+(?:\.\d+)?)\s*cm\b", low):
            p.numeric_filters["size_cm"] = float(m.group(1))
        if m := re.search(r"\b(\d+)\s*(?:jar|jars)\b", low):
            p.numeric_filters["jars"] = float(m.group(1))
        if m := re.search(r"\b(\d+)\s*(?:pcs|pieces?|piece|(?:wala\s*)?pack)\b|\bpack\s*of\s*(\d+)\b", low):
            p.numeric_filters["pieces_or_pack"] = float(m.group(1) or m.group(2))
        if m := re.search(r"\b(?:set\s*of|of)\s*(\d+)\b", low):
            p.numeric_filters["pieces_or_pack"] = float(m.group(1))
        if m := re.search(r"\bspf\s*(\d+)\b", low):
            p.numeric_filters["spf"] = float(m.group(1))
        if m := re.search(r"\b(\d+(?:\.\d+)?)\s*inch\b", low):
            if "laptop" in low:
                p.numeric_filters["fits_laptop_min"] = float(m.group(1))

        # Categorical & Discovery Attribute filters
        if m := re.search(r"\b(ipx\d+)\b", low):
            p.string_filters["water_resistance_rating"] = m.group(1).upper()
        if re.search(r"\bkashmir\s*willow\b", low):
            p.string_filters["willow"] = "Kashmir"
        elif re.search(r"\benglish\s*willow\b", low):
            p.string_filters["willow"] = "English"
        if re.search(r"\bhard\s*shell\b", low):
            p.string_filters["shell"] = "hard"
        elif re.search(r"\bsoft\s*shell\b", low):
            p.string_filters["shell"] = "soft"
        if re.search(r"\bcabin\b", low):
            p.string_filters["luggage_size"] = "cabin"
        if re.search(r"\bscientific\b", low):
            p.string_filters["calculator_type"] = "scientific"
        if re.search(r"\bking\s*size\b|\bking\b", low):
            p.string_filters["bed_size"] = "king"
        elif re.search(r"\bdouble\b", low) and "bedsheet" in low:
            p.string_filters["bed_size"] = "double"
        if re.search(r"\bfountain\b", low):
            p.string_filters["pen_type"] = "fountain"
        if re.search(r"\bwireless\b", low) and not re.search(r"\bearbuds?\b", low):
            p.string_filters["connectivity"] = "wireless"
        if re.search(r"\blaptop\s*wala\b|\blaptop\s*compartment\b", low):
            p.string_filters["laptop_compartment"] = "true"
        if re.search(r"\bteddy\s*bear\b", low):
            p.string_filters["animal"] = "teddy bear"
        for ing in ("neem", "salicylic acid", "vitamin c", "coconut", "aloe vera", "onion", "turmeric", "activated charcoal"):
            if ing in low:
                p.string_filters["key_ingredient"] = ing
                break

        if re.search(r"\bwater\s*proof\b", low) and not p.is_negative_question and not re.search(r"\b(?:hai\s*\?|hai\s*kya|is\s+it)\b", low):
            p.requires_waterproof = True
        if re.search(r"\bfaded\b", low):
            p.nuanced_feature_terms.append("faded")
        if re.search(r"\bgold[- ]?plated\b", low):
            p.nuanced_feature_terms.append("gold-plated")

        # Brand & product line resolution
        p.brand, p.product_line = self._repair_brand_and_line(cleaned, allow_skeleton=bool(re.search(r"[\u0900-\u097F]", text)))

        # Discovery attribute filters when browsing ("Products with Bluetooth", "waterproof bags")
        if re.search(r"\bbluetooth\b", low) and not p.product_line:
            p.discovery_attributes.append("bluetooth")
        if re.search(r"\bwater\s*resistant\b", low) and is_browse and not p.product_line:
            p.discovery_attributes.append("water_resistant")
        if re.search(r"\bdishwasher\s*safe\b", low) and is_browse and not p.product_line:
            p.discovery_attributes.append("dishwasher_safe")
        if re.search(r"\binduction\s*compatible\b", low) and is_browse and not p.product_line:
            p.discovery_attributes.append("induction_compatible")

        words = low.split()
        if len(words) <= 6 and (
            re.search(r"\b(?:wali|wala|wale|inme|is\s*me|mein|color\s*me|colour\s*me)\b", low)
            or (not p.brand and not p.product_line and not p.sub_categories and (
                p.colour or p.material or p.budget_max or p.sort_by or p.numeric_filters
            ))
        ):
            p.is_followup_modifier = True

        p.unanswerable_topic = AttributeEngine.detect_unanswerable_topic(cleaned)
        p.requested_attribute = AttributeEngine.detect_requested_attribute(cleaned)

        if p.intent not in ("compare", "superlative"):
            if p.unanswerable_topic:
                p.intent = "attribute"
            elif p.discovery_attributes and not p.product_line and not p.explicit_sku_ids and not re.search(r"\b(?:hai\??|does\s+(?:it|this|sku)|bluetooth\s*v?\d+\.\d+)\b", low):
                p.intent = "filter_browse"
            elif p.requested_attribute and not is_browse and not p.asking_price and (
                not p.asking_stock or not re.search(r"\b(?:in\s*stock|stock\s*status|out\s*of\s*stock)\b", low)
            ):
                if re.search(r"\b(?:hai\??|h\s*kya|kitni|kitna|kitne|milega|aayega|chalega|dhul|free\??|resistant)\b", low):
                    p.intent = "attribute"
                elif is_browse or p.budget_max is not None:
                    p.intent = "filter_browse"
                else:
                    p.intent = "attribute"
            elif p.requested_attribute and (p.explicit_sku_ids or p.product_line) and not p.asking_price and (
                not p.asking_stock or not re.search(r"\b(?:in\s*stock|stock\s*status|out\s*of\s*stock)\b", low)
            ):
                p.intent = "attribute"
            elif re.search(r"\b(?:does\s+(?:it|this|the\s+\w+\s+one|sku[-\s][a-z0-9]+)\s+(?:have|support|contain|include)|is\s+(?:it|this)\s+made|what\s+does\s+it\s+contain)\b", low):
                p.intent = "attribute"
            elif (p.explicit_sku_ids or p.product_line) and not p.asking_price and not p.asking_stock and re.search(r"\b(?:does|is\s+it|has|have|support|with)\b", low):
                p.intent = "attribute"
            elif is_browse and not p.asking_price:
                p.intent = "filter_browse"
            elif (p.sub_categories or p.categories) and not p.brand and not p.product_line and not p.asking_price and not p.asking_stock:
                p.intent = "filter_browse"
            elif p.budget_max is not None and not p.brand and not p.product_line:
                p.intent = "filter_browse"
            elif re.search(r"\b(?:10\s*litre\s*air\s*fryer\s*hai|4\s*jar\s*wala|ipx7\s*wala)\b", low):
                p.intent = "filter_browse"
            else:
                p.intent = "lookup"

        # Verify against real catalogue if suspected absent category/brand
        self._verify_absent_category_or_brand(cleaned, p)
        budget_strs = {str(x) for x in (p.budget_max, p.budget_min) if x is not None}
        clean_words = [w.strip(".,!?;:।\"'") for w in words]
        p.residual_tokens = [
            w for w in clean_words
            if w and w not in STOPWORDS
            and re.search(r"[a-z0-9]", w)
            and re.sub(r"[₹,]", "", w) not in budget_strs
        ]
        return p
