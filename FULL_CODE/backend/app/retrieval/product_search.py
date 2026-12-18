"""Structured Product Search & Hybrid Retrieval Engine."""
from __future__ import annotations

from collections import Counter
import re
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

import numpy as np
from rapidfuzz import fuzz

from app.retrieval.catalogue_loader import (
    CatalogueIndex,
    compact_str,
    extract_product_materials,
    extract_product_sizes,
    norm_str,
)
from app.retrieval.multilingual import HINGLISH_LEXICON
from app.retrieval.query_parser import ParsedQuery, STOPWORDS

# Words accounted for by structured attributes, modifiers, policies, or query framing
# (never flagged as missing product nouns/brands).
NON_NOUN_QUERY_WORDS: Set[str] = set(STOPWORDS) | set(HINGLISH_LEXICON) | {
    "colour", "color", "shade", "material", "materials", "size", "sizes", "rating",
    "ratings", "review", "reviews", "stars", "spec", "specs", "specification",
    "specifications", "detail", "details", "feature", "features", "description",
    "variant", "variants", "option", "options", "compare", "difference", "between",
    "return", "returns", "returnable", "refund", "delivery", "shipping", "warranty",
    "guarantee", "cod", "cancel", "cancellation", "discount", "off", "save",
    "bluetooth", "wireless", "wired", "water", "resistant", "resistance", "proof",
    "waterproof", "washable", "rechargeable", "cordless", "foldable", "backlit",
    "braided", "blackout", "insulated", "leak", "airtight", "dishwasher", "safe",
    "induction", "compatible", "microwave", "paraben", "sulphate", "sulfate", "free",
    "non", "sticky", "toxic", "bpa", "battery", "life", "runtime", "backup", "power",
    "capacity", "watt", "watts", "wattage", "litre", "litres", "liter", "liters",
    "ltr", "mah", "mm", "cm", "inch", "ml", "kg", "gm", "pack", "pcs", "piece",
    "pieces", "set", "sets", "containers", "container", "jar", "jars", "spf",
    "vitamin", "salicylic", "acid", "activated", "charcoal", "coconut", "neem",
    "aloe", "vera", "turmeric", "onion", "ink", "fountain", "gel", "ball", "shoe",
    "shoes", "compartment", "compartments", "pocket", "pockets", "zip", "hooded",
    "hood", "sleeve", "sleeves", "neck", "fit", "slim", "regular", "straight",
    "king", "queen", "single", "double", "cabin", "hard", "soft", "shell", "kashmir",
    "english", "willow", "usb", "type", "aux", "jack", "connector", "ports",
    "anc", "noise", "cancellation", "mic", "microphone", "fingerprint", "sensor",
    "fast", "quick", "charging", "charge", "wheels", "lock", "tsa", "rain", "cover",
    "rfid", "blocking", "mens", "men", "womens", "women", "boys", "girls", "kids",
    "unisex", "adults", "children", "child", "suitable", "comfortable", "quality",
    "heavy", "lightweight", "durable", "stylish", "modern", "classic", "new",
    "latest", "original", "small", "medium", "large", "big", "long", "short",
    "mini", "ultra", "pro", "max", "plus", "lite", "wear", "wearable", "wearables",
    "product", "line", "model", "brand", "category", "items", "item", "products",
    "they", "them", "their", "after", "before", "during", "while", "opening",
    "open", "opened", "seal", "broken", "break", "used", "dono", "donon",
    "karo", "karen", "will", "would", "could", "should", "may", "if", "when",
    "where", "why", "than", "then", "also", "too", "very", "really", "better",
    "cheaper", "costlier", "store", "retail", "online", "support", "supports",
    "contain", "contains", "include", "includes", "work", "works", "working",
    "milta", "milti", "milte", "diya", "hai", "hota", "hoti", "vala", "vale",
    "vali", "pack", "packs",
    "footwear", "apparel", "clothing", "clothes", "garments", "accessories",
    "appliances", "electronics", "furniture", "groceries", "personal", "care",
    "home", "kitchen", "sports", "fitness", "stationery", "office", "toys",
    "games", "bags", "luggage", "beauty",
}

SUBCATEGORY_SYNONYM_WORDS: Set[str] = {
    "headphone", "headphones", "headset", "headsets", "earphone", "earphones",
    "earbud", "earbuds", "sneaker", "sneakers", "sandal", "sandals", "slipper",
    "slippers", "flip", "flop", "flops", "chappal", "shoe", "shoes", "kettle",
    "kettles", "bottle", "bottles", "flask", "flasks", "mug", "mugs", "pan",
    "pans", "skillet", "skillets", "tawa", "kadai", "wok", "woks", "cooker",
    "cookers", "toaster", "toasters", "blender", "blenders", "mixer", "mixers",
    "grinder", "grinders", "fryer", "fryers", "airfryer", "iron", "irons",
    "fan", "fans", "heater", "heaters", "cooktop", "cooktops", "chulha",
    "bedsheet", "bedsheets", "curtain", "curtains", "drape", "drapes", "towel",
    "towels", "cushion", "covers", "bag", "bags", "backpack", "backpacks",
    "duffel", "duffels", "trolley", "luggage", "suitcase", "handbag", "handbags",
    "satchel", "tote", "wallet", "wallets", "sleeve", "sleeves", "stand",
    "stands", "holder", "cable", "cables", "charger", "chargers", "mouse",
    "mice", "keyboard", "keyboards", "speaker", "speakers", "kurta", "kurtas",
    "kurti", "kurtis", "saree", "sarees", "shirt", "shirts", "jeans",
    "hoodie", "hoodies", "sweatshirt", "jacket", "jackets", "trouser",
    "trousers", "pant", "pants", "wash", "facewash", "shampoo", "oil",
    "lotion", "moisturizer", "sunscreen", "lip", "balm", "deodorant",
    "perfume", "dryer", "straightener", "trimmer", "trimmers", "football",
    "footballs", "bat", "bats", "racket", "rackets", "dumbbell", "dumbbells",
    "glove", "gloves", "band", "bands", "rope", "ropes", "mat", "mats",
    "yoga", "calculator", "calculators", "pen", "pens", "pencil", "pencils",
    "crayon", "crayons", "pastel", "pastels", "notebook", "notebooks", "block",
    "blocks", "puzzle", "puzzles", "toy", "toys", "teddy", "bear", "bank", "banks",
}


class ProductSearchEngine:
    """Filters and ranks catalogue products strictly from verified fields & attributes."""

    def __init__(self, catalogue: CatalogueIndex):
        self.cat = catalogue
        self._prod_search_tokens: List[Set[str]] = []
        self._prod_desc_tokens: List[Set[str]] = []
        self._prod_compact_title_sub: List[str] = []
        self._prod_raw_hay: List[str] = []
        self._prod_idx_by_id: Dict[int, int] = {}
        # Precomputed discovery filter vectors for zero-allocation browsing
        self._prod_meta: List[Tuple[str, str, str, str, str, str, str, Optional[int], str, str, Tuple[str, ...], FrozenSet[str], Tuple[str, ...], FrozenSet[str]]] = []
        self._parsed_query_cache: Dict[str, ParsedQuery] = {}
        self._shared_query_cache: Dict[str, Dict[int, float]] = {}
        self._search_token_inv: Dict[str, Set[int]] = {}
        self._desc_token_inv: Dict[str, Set[int]] = {}
        self._token_idx_cache: Dict[Tuple[str, bool], Optional[Set[int]]] = {}

        for i, p in enumerate(catalogue.products):
            self._prod_idx_by_id[id(p)] = i
            attrs = p.get("attributes") or {}
            attr_bits: List[str] = []
            for av in attrs.values():
                if isinstance(av, list):
                    attr_bits.extend(str(x) for x in av)
                elif isinstance(av, bool):
                    continue
                elif av is not None:
                    attr_bits.append(str(av))
            raw_meta = f"{p.get('product_id') or ''} {p['title']} {p['brand']} {p['sub_category']} {p['category']} " + " ".join(attr_bits)
            toks = set(norm_str(raw_meta).split())
            desc_toks = toks | set(norm_str(p.get("description") or "").split())
            self._prod_search_tokens.append(toks)
            self._prod_desc_tokens.append(desc_toks)
            for tok in toks:
                bucket = self._search_token_inv.get(tok)
                if bucket is None:
                    self._search_token_inv[tok] = {i}
                else:
                    bucket.add(i)
            for tok in desc_toks:
                bucket = self._desc_token_inv.get(tok)
                if bucket is None:
                    self._desc_token_inv[tok] = {i}
                else:
                    bucket.add(i)
            self._prod_compact_title_sub.append(compact_str(f"{p['title']} {p['sub_category']} {p['brand']}"))
            self._prod_raw_hay.append(f"{raw_meta} {p.get('description') or ''}".lower())

            p_cat = (p.get("category") or "").strip()
            p_sub = (p.get("sub_category") or "").strip()
            p_brand = (p.get("brand") or "").strip()
            p_stock = (p.get("stock_status") or "").strip().lower()
            p_price = p.get("price_inr")
            p_price_int = int(p_price) if p_price is not None else None
            p_col = str(attrs.get("colour") or "").strip()
            p_mats = tuple(p.get("_materials") if "_materials" in p else extract_product_materials(attrs))
            p_mats_low = frozenset(p.get("_materials_low") if "_materials_low" in p else (m.lower() for m in p_mats))
            p_sizes = tuple(p.get("_sizes") if "_sizes" in p else extract_product_sizes(attrs))
            p_sizes_low = frozenset(p.get("_sizes_low") if "_sizes_low" in p else (s.lower() for s in p_sizes))
            self._prod_meta.append((
                p_cat,
                p_cat.lower(),
                p_sub,
                p_sub.lower(),
                p_brand,
                p_brand.lower(),
                p_stock,
                p_price_int,
                p_col,
                p_col.lower(),
                p_mats,
                p_mats_low,
                p_sizes,
                p_sizes_low,
            ))

        # Precompute unfiltered default facets & sorted pages once
        self._default_sorted_by: Dict[str, List[Dict[str, Any]]] = {
            "relevance": sorted(catalogue.products, key=lambda x: (int(x["price_inr"]), x.get("product_id") or "")),
            "price_asc": sorted(catalogue.products, key=lambda x: (int(x["price_inr"]), x.get("product_id") or "")),
            "price_desc": sorted(catalogue.products, key=lambda x: (-int(x["price_inr"]), x.get("product_id") or "")),
            "rating_desc": sorted(catalogue.products, key=lambda x: (-(x["rating"] or 0.0), -int(x["review_count"]), x.get("product_id") or "")),
        }
        self._default_facets: Optional[Dict[str, Any]] = None
        _, _, self._default_facets = self._compute_browse(limit=1, offset=0)

    def parse_query_cached(self, query: str) -> ParsedQuery:
        key = (query or "").strip()
        cached = self._parsed_query_cache.get(key)
        if cached is not None:
            return cached
        from app.retrieval.query_parser import QueryParser

        parsed = QueryParser(self.cat).parse(key)
        if len(self._parsed_query_cache) >= 512:
            self._parsed_query_cache.clear()
        self._parsed_query_cache[key] = parsed
        return parsed

    @staticmethod
    def _token_matches_product(tok: str, p_tokens: Set[str], p_compact: str) -> bool:
        t = tok.strip().lower()
        if not t or len(t) < 2:
            return True
        if t in p_tokens:
            return True
        # Simple singular/plural stem match
        if len(t) >= 4:
            if t.endswith("es") and t[:-2] in p_tokens:
                return True
            if t.endswith("s") and t[:-1] in p_tokens:
                return True
            if (t + "s") in p_tokens or (t + "es") in p_tokens:
                return True
        # Joined compound term match (e.g. airfryer -> Air Fryer, facewash -> Face Wash)
        if len(t) >= 5 and t in p_compact:
            return True
        # Fuzzy typo tolerance on meaningful words (e.g. glidsoft -> glidesoft, runing -> running)
        if len(t) >= 5:
            for dt in p_tokens:
                if len(dt) >= 4 and abs(len(t) - len(dt)) <= 2 and fuzz.ratio(t, dt) >= 82:
                    return True
        return False

    def _matching_indices_for_token(self, tok: str, include_desc: bool = False) -> Optional[Set[int]]:
        """Return exact + plural + compound + fuzzy matching product indices in O(vocab) using inverted index."""
        t = tok.strip().lower()
        if not t:
            return None
        if len(t) < 2:
            if t.isdigit():
                inv_single = self._desc_token_inv if include_desc else self._search_token_inv
                return inv_single.get(t, set())
            return None  # non-digit single character wildcard

        cache_key = (t, include_desc)
        if cache_key in self._token_idx_cache:
            return self._token_idx_cache[cache_key]

        inv = self._desc_token_inv if include_desc else self._search_token_inv
        hits: Set[int] = set()

        exact = inv.get(t)
        if exact:
            hits |= exact

        if len(t) >= 4:
            for cand_form in (
                t[:-2] if t.endswith("es") else "",
                t[:-1] if t.endswith("s") else "",
                t + "s",
                t + "es",
            ):
                if cand_form:
                    stem_hits = inv.get(cand_form)
                    if stem_hits:
                        hits |= stem_hits

        if len(t) >= 5:
            # Joined compound check (e.g. airfryer -> Air Fryer)
            for idx, p_comp in enumerate(self._prod_compact_title_sub):
                if t in p_comp:
                    hits.add(idx)

            # Fuzzy tolerance evaluated once per unique vocabulary token, not per product
            t_len = len(t)
            for vocab_tok, vocab_indices in inv.items():
                if len(vocab_tok) >= 4 and abs(t_len - len(vocab_tok)) <= 2 and fuzz.ratio(t, vocab_tok) >= 82:
                    hits |= vocab_indices

        if len(self._token_idx_cache) >= 2048:
            self._token_idx_cache.clear()
        self._token_idx_cache[cache_key] = hits
        return hits

    def _collect_unexplained_tokens(self, parsed: ParsedQuery) -> List[str]:
        """Return meaningful content tokens not already explained by parsed filters/entities."""
        accounted: Set[str] = set(NON_NOUN_QUERY_WORDS)
        for text_field in (parsed.brand, parsed.product_line, parsed.colour, parsed.material, parsed.gender):
            if text_field:
                accounted |= set(norm_str(text_field).split())
        for lst in (parsed.sub_categories, parsed.categories, parsed.discovery_attributes, parsed.nuanced_feature_terms):
            for entry in lst:
                accounted |= set(norm_str(entry).split())
        for val in parsed.string_filters.values():
            accounted |= set(norm_str(str(val)).split())

        def _skel_tok(s: str) -> str:
            return re.sub(r"[aeiou]", "", re.sub(r"([a-z])\1+", r"\1", s).replace("ks", "x"))

        if parsed.brand:
            b_comp = compact_str(parsed.brand)
            for t in parsed.residual_tokens:
                tl = norm_str(t)
                if len(tl) >= 3 and (
                    tl in b_comp
                    or fuzz.ratio(tl, b_comp) >= 78
                    or (parsed.language == "hi" and fuzz.ratio(_skel_tok(tl), _skel_tok(b_comp)) >= 85)
                ):
                    accounted.add(tl)
        if parsed.product_line:
            line_comp = compact_str(parsed.product_line)
            for lt in norm_str(parsed.product_line).split():
                for t in parsed.residual_tokens:
                    tl = norm_str(t)
                    if len(tl) >= 2 and (
                        tl in line_comp
                        or fuzz.ratio(tl, lt) >= 78
                        or (parsed.language == "hi" and len(tl) >= 4 and fuzz.ratio(_skel_tok(tl), _skel_tok(lt)) >= 85)
                    ):
                        accounted.add(tl)
        if parsed.sub_categories:
            accounted |= SUBCATEGORY_SYNONYM_WORDS
        for sub in parsed.sub_categories:
            sub_comp = compact_str(sub)
            for t in parsed.residual_tokens:
                tl = norm_str(t)
                if len(tl) >= 4 and (tl in sub_comp or sub_comp.startswith(tl) or fuzz.ratio(tl, sub_comp) >= 78):
                    accounted.add(tl)

        unexplained: List[str] = []
        for raw_t in parsed.residual_tokens:
            for t in norm_str(raw_t).split():
                if not t or len(t) < 3 or t.isdigit() or re.match(r"^\d+(?:\.\d+)?(?:w|mm|cm|ml|mah|l|g|kg|in|k)$", t):
                    continue
                if t in accounted:
                    continue
                # Check singular/plural variants against accounted
                if (t.endswith("s") and t[:-1] in accounted) or ((t + "s") in accounted):
                    continue
                if t not in unexplained:
                    unexplained.append(t)
        return unexplained

    @staticmethod
    def _matches_numeric(p: Dict[str, Any], num_filters: Dict[str, float]) -> bool:
        attrs = p.get("attributes") or {}
        for k, target in num_filters.items():
            if k == "watt_any":
                val = attrs.get("wattage_w", attrs.get("output_w"))
                if val is None or abs(float(val) - target) > 1e-6:
                    return False
            elif k == "volume_or_cap_ml":
                val = attrs.get("volume_ml", attrs.get("capacity_ml"))
                if val is None or abs(float(val) - target) > 1e-6:
                    return False
            elif k == "pieces_or_pack":
                val = attrs.get("pieces", attrs.get("pack_of", attrs.get("containers")))
                if val is None or abs(float(val) - target) > 1e-6:
                    return False
            elif k == "fits_laptop_min":
                val = attrs.get("fits_laptop_upto_in")
                if val is None or float(val) < target:
                    return False
            elif k == "length_any":
                val = attrs.get("length_m", attrs.get("cable_length_m", attrs.get("saree_length_m")))
                if val is None or abs(float(val) - target) > 1e-6:
                    return False
            elif k == "size_cm":
                matched_cm = False
                for ck in ("diameter_cm", "height_cm", "length_cm"):
                    cval = attrs.get(ck)
                    if cval is not None and abs(float(cval) - target) <= 1e-6:
                        matched_cm = True
                        break
                if not matched_cm:
                    return False
            else:
                val = attrs.get(k)
                if val is None or abs(float(val) - target) > 1e-6:
                    return False
        return True

    @staticmethod
    def _matches_string_filters(p: Dict[str, Any], str_filters: Dict[str, str]) -> bool:
        attrs = p.get("attributes") or {}
        for k, target in str_filters.items():
            if k == "laptop_compartment":
                if attrs.get("laptop_compartment") is not True:
                    return False
            elif k == "connectivity":
                val = str(attrs.get("connectivity", "")).lower()
                if target == "wireless":
                    is_wireless = (
                        val in ("wireless", "bluetooth")
                        or "bluetooth_version" in attrs
                        or p["sub_category"] == "Wireless Earbuds"
                    )
                    if not is_wireless:
                        return False
                elif val != target.lower():
                    return False
            else:
                val = attrs.get(k)
                if val is None:
                    return False
                if str(val).strip().lower() != target.strip().lower():
                    return False
        return True

    @staticmethod
    def _material_matches(actual: str, requested: str) -> bool:
        a = actual.strip().lower()
        r = requested.strip().lower()
        if not a or not r:
            return False
        if a == r:
            return True
        # Distinguish genuine leather vs faux/synthetic leather
        if r == "leather" and ("faux" in a or "synthetic" in a or "pu" in a):
            return False
        # Safe base-material containment across multi-word variants (e.g. cotton -> cotton denim)
        a_tokens = set(re.findall(r"[a-z0-9]+", a))
        r_tokens = set(re.findall(r"[a-z0-9]+", r))
        return bool(r_tokens) and r_tokens.issubset(a_tokens)

    @staticmethod
    def _title_gender_matches(title: str, requested_gender: str) -> bool:
        low_t = title.lower()
        req = requested_gender.lower()
        if req == "women":
            return bool(re.search(r"\b(?:women'?s?|ladies)\b", low_t))
        if req == "men":
            return bool(re.search(r"\bmen'?s?\b", low_t))
        if req == "boys":
            return bool(re.search(r"\bboys?'?\b", low_t))
        if req == "girls":
            return bool(re.search(r"\bgirls?'?\b", low_t))
        if req == "kids":
            return bool(re.search(r"\b(?:kids?'?|boys?'?|girls?'?|children)\b", low_t))
        return False

    def filter_candidates(
        self,
        parsed: ParsedQuery,
        candidate_pool_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Apply strict deterministic constraints over catalogue or existing candidate pool."""
        if candidate_pool_ids:
            pool = [self.cat.by_id[pid] for pid in candidate_pool_ids if pid in self.cat.by_id]
        else:
            pool = self.cat.products

        results: List[Dict[str, Any]] = []
        for p in pool:
            attrs = p.get("attributes") or {}

            if parsed.explicit_sku_ids and p["product_id"] not in parsed.explicit_sku_ids:
                continue

            # If a single explicit SKU was selected directly (e.g. Ask button), keep it guaranteed unless comparing peers
            if len(parsed.explicit_sku_ids) == 1 and p["product_id"] == parsed.explicit_sku_ids[0] and candidate_pool_ids == [parsed.explicit_sku_ids[0]]:
                results.append(p)
                continue

            if parsed.brand and p["brand"].lower() != parsed.brand.lower():
                continue

            if parsed.product_line:
                pl_low = parsed.product_line.lower()
                if " " in pl_low:
                    if compact_str(pl_low) not in compact_str(p["title"]):
                        continue
                else:
                    if pl_low not in p.get("_line_short", "").lower() and pl_low not in norm_str(p["title"]).split():
                        continue

            if parsed.sub_categories and p["sub_category"] not in parsed.sub_categories:
                continue

            if parsed.categories and p["category"] not in parsed.categories:
                continue

            if parsed.budget_max is not None and int(p["price_inr"]) > parsed.budget_max:
                continue
            if parsed.budget_min is not None and int(p["price_inr"]) < parsed.budget_min:
                continue

            if parsed.require_in_stock and p["stock_status"] == "out_of_stock":
                continue

            if parsed.colour:
                c_val = str(attrs.get("colour", "")).strip().lower()
                ink_val = str(attrs.get("ink_colour", "")).strip().lower()
                if c_val != parsed.colour.lower() and ink_val != parsed.colour.lower():
                    continue

            if parsed.material:
                m_val = str(attrs.get("material", "")).strip().lower()
                u_val = str(attrs.get("upper_material", "")).strip().lower()
                if not (
                    self._material_matches(m_val, parsed.material)
                    or self._material_matches(u_val, parsed.material)
                ):
                    continue

            if parsed.gender:
                g_val = str(attrs.get("gender", "")).strip().lower()
                if g_val:
                    if parsed.gender == "kids":
                        if g_val not in ("kids", "boys", "girls"):
                            continue
                    elif g_val != parsed.gender.lower():
                        continue
                elif not self._title_gender_matches(p["title"], parsed.gender):
                    continue

            if parsed.numeric_filters and not self._matches_numeric(p, parsed.numeric_filters):
                continue

            if parsed.string_filters and not self._matches_string_filters(p, parsed.string_filters):
                continue

            if parsed.discovery_attributes:
                skip_disc = False
                for da in parsed.discovery_attributes:
                    if da == "bluetooth":
                        has_bt = (
                            str(attrs.get("connectivity", "")).lower() == "bluetooth"
                            or "bluetooth_version" in attrs
                            or "bluetooth" in p["title"].lower()
                            or "bluetooth" in p["sub_category"].lower()
                        )
                        if not has_bt:
                            skip_disc = True
                            break
                    elif da == "battery_life":
                        if attrs.get("battery_life_hours") is None and attrs.get("runtime_min") is None:
                            skip_disc = True
                            break
                    elif da == "water_resistant":
                        if attrs.get("water_resistant") is not True and "water_resistance_rating" not in attrs:
                            skip_disc = True
                            break
                    elif da in ("dishwasher_safe", "induction_compatible"):
                        if attrs.get(da) is not True:
                            skip_disc = True
                            break
                if skip_disc:
                    continue

            results.append(p)

        if parsed.material and results:
            req_mat = parsed.material.strip().lower()
            exact_mat = [
                p
                for p in results
                if str((p.get("attributes") or {}).get("material", "")).strip().lower() == req_mat
                or str((p.get("attributes") or {}).get("upper_material", "")).strip().lower() == req_mat
            ]
            if exact_mat:
                return exact_mat

        return results

    def search_and_rank(
        self,
        parsed: ParsedQuery,
        candidate_pool_ids: Optional[List[str]] = None,
    ) -> Tuple[List[Dict[str, Any]], str]:
        """Return strictly matched products and match quality ('exact_structured' | 'hybrid_ranked' | 'empty')."""
        filtered = self.filter_candidates(parsed, candidate_pool_ids=candidate_pool_ids)
        if not filtered:
            return [], "empty"

        has_structured_anchor = bool(
            parsed.explicit_sku_ids
            or parsed.product_line
            or parsed.brand
            or parsed.sub_categories
            or parsed.categories
            or parsed.discovery_attributes
            or parsed.numeric_filters
            or parsed.string_filters
            or parsed.material
            or parsed.colour
            or parsed.gender
            or parsed.budget_max is not None
            or candidate_pool_ids
        )

        score_query = " ".join(parsed.residual_tokens) if parsed.residual_tokens else (parsed.normalized_text or parsed.raw_text)
        idx_map = self._prod_idx_by_id

        if has_structured_anchor:
            # Verify any unexplained brand/product-noun tokens actually match the candidates
            # (prevents "Fossil leather wallet" returning Jholi wallets or "wireless webcam" returning keyboards).
            if not parsed.explicit_sku_ids and not candidate_pool_ids and not parsed.is_followup_modifier:
                unexplained = self._collect_unexplained_tokens(parsed)
                if unexplained:
                    allowed_ids: Optional[Set[int]] = None
                    for tok in unexplained:
                        m_set = self._matching_indices_for_token(tok, include_desc=False)
                        if m_set is not None:
                            allowed_ids = m_set if allowed_ids is None else (allowed_ids & m_set)
                            if not allowed_ids:
                                return [], "empty"
                    if allowed_ids is not None:
                        strict_filtered = [p for p in filtered if idx_map[id(p)] in allowed_ids]
                        if not strict_filtered:
                            return [], "empty"
                        filtered = strict_filtered

            scores = self.cat.hybrid_scores(score_query)
            if parsed.sort_by == "battery_desc":
                filtered_sorted = sorted(
                    filtered,
                    key=lambda x: (
                        -float((x.get("attributes") or {}).get("battery_life_hours") or (x.get("attributes") or {}).get("runtime_min") or 0),
                        -float(scores[idx_map[id(x)]]),
                        int(x["price_inr"]),
                    ),
                )
            elif parsed.sort_by == "rating_desc":
                filtered_sorted = sorted(
                    filtered,
                    key=lambda x: (-(x.get("rating") or 0.0), -int(x.get("review_count", 0)), int(x["price_inr"])),
                )
            else:
                filtered_sorted = sorted(
                    filtered,
                    key=lambda x: (-float(scores[idx_map[id(x)]]), int(x["price_inr"]), x.get("product_id") or ""),
                )
            return filtered_sorted, "exact_structured"

        content_tokens = self._collect_unexplained_tokens(parsed)
        if not content_tokens:
            return [], "empty"

        # Require meaningful content tokens of open-ended queries to genuinely match the candidate
        # via the O(vocab) inverted index instead of scanning all 5,000 products with RapidFuzz.
        allowed_ids: Optional[Set[int]] = None
        for tok in content_tokens:
            m_set = self._matching_indices_for_token(tok, include_desc=False)
            if m_set is not None:
                allowed_ids = m_set if allowed_ids is None else (allowed_ids & m_set)
                if not allowed_ids:
                    return [], "empty"

        if allowed_ids is None:
            token_matched = filtered
        elif len(filtered) == len(self.cat.products):
            token_matched = [self.cat.products[i] for i in allowed_ids]
        else:
            token_matched = [p for p in filtered if idx_map[id(p)] in allowed_ids]
        if not token_matched:
            return [], "empty"

        scores = self.cat.hybrid_scores(score_query)
        scored = [(float(scores[idx_map[id(p)]]), p) for p in token_matched]
        scored.sort(key=lambda t: (-t[0], int(t[1]["price_inr"]), t[1].get("product_id") or ""))
        top_score = scored[0][0]
        if top_score < 0.20:
            return [], "empty"
        good = [p for sc, p in scored if sc >= max(0.20, top_score * 0.78)]
        return good, "hybrid_ranked"

    def match_query_shared(self, query: str) -> Dict[int, float]:
        """
        Shared product-matching engine used by both Product Discovery and AI Assistant.
        Uses QueryParser + search_and_rank for full synonym, measurement, spec, and
        attribute resolution, with strict out-of-catalogue parity.
        """
        q_clean = (query or "").strip()
        if not q_clean:
            return {}

        cached_hits = self._shared_query_cache.get(q_clean)
        if cached_hits is not None:
            return cached_hits

        q_raw_low = q_clean.lower()

        # 1. Exact or partial SKU lookup (case-insensitive)
        if re.match(r"^sku[-_a-z0-9]*$", q_raw_low):
            sku_hits: Dict[int, float] = {}
            for i, p in enumerate(self.cat.products):
                pid_low = (p.get("product_id") or "").lower()
                if pid_low == q_raw_low:
                    sku_hits[i] = 100.0
                elif q_raw_low in pid_low:
                    sku_hits[i] = 50.0
            if sku_hits:
                if len(self._shared_query_cache) >= 512:
                    self._shared_query_cache.clear()
                self._shared_query_cache[q_clean] = sku_hits
                return sku_hits

        # 2. Shared QueryParser + search_and_rank pipeline
        parsed_q = self.parse_query_cached(q_clean)

        if parsed_q.intent == "out_of_catalogue":
            empty_hits: Dict[int, float] = {}
            if len(self._shared_query_cache) >= 512:
                self._shared_query_cache.clear()
            self._shared_query_cache[q_clean] = empty_hits
            return empty_hits

        ranked_hits, _ = self.search_and_rank(parsed_q)
        if ranked_hits:
            matched_scores: Dict[int, float] = {}
            for rank_pos, prod in enumerate(ranked_hits):
                idx = self._prod_idx_by_id.get(id(prod))
                if idx is None:
                    continue
                score = 1000.0 - float(rank_pos)
                if q_raw_low in (prod.get("title") or "").lower():
                    score += 100.0
                matched_scores[idx] = score
            if len(self._shared_query_cache) >= 512:
                self._shared_query_cache.clear()
            self._shared_query_cache[q_clean] = matched_scores
            return matched_scores

        # 3. Literal / partial token fallback for verified catalogue descriptions/titles
        # when QueryParser didn't reject the query as out-of-catalogue.
        # Strictly preserve any structured constraints (e.g. thickness_mm, colour, material, budget)
        # so missing variants like "yoga mat 5 mm" never return wrong variants like "10 mm".
        has_hard_constraints = bool(
            parsed_q.explicit_sku_ids
            or parsed_q.brand
            or parsed_q.product_line
            or parsed_q.sub_categories
            or parsed_q.categories
            or parsed_q.colour
            or parsed_q.material
            or parsed_q.gender
            or parsed_q.budget_max is not None
            or parsed_q.budget_min is not None
            or parsed_q.require_in_stock
            or parsed_q.numeric_filters
            or parsed_q.string_filters
            or parsed_q.discovery_attributes
        )
        strict_pool_indices: Optional[Set[int]] = None
        if has_hard_constraints:
            strict_pool = self.filter_candidates(parsed_q)
            if not strict_pool:
                if len(self._shared_query_cache) >= 512:
                    self._shared_query_cache.clear()
                self._shared_query_cache[q_clean] = {}
                return {}
            strict_pool_indices = {
                self._prod_idx_by_id[id(p)] for p in strict_pool if id(p) in self._prod_idx_by_id
            }

        q_norm = norm_str(q_clean)
        q_tokens = [t for t in q_norm.split() if t and t not in STOPWORDS and (len(t) >= 2 or t.isdigit())]
        if not q_tokens:
            return {}

        if not any(len(t) >= 3 for t in q_tokens) and len(compact_str(q_clean)) < 2:
            return {}

        # Intersect inverted description-token index first instead of full 5,000-row RapidFuzz loop
        token_candidates: Optional[Set[int]] = None
        for tok in q_tokens:
            m_set = self._matching_indices_for_token(tok, include_desc=True)
            if m_set is not None:
                token_candidates = m_set if token_candidates is None else (token_candidates & m_set)
                if not token_candidates:
                    break

        candidate_indices: Set[int] = set(token_candidates) if token_candidates is not None else set(range(len(self.cat.products)))
        if len(q_raw_low) >= 3:
            for i, hay_raw in enumerate(self._prod_raw_hay):
                if q_raw_low in hay_raw:
                    candidate_indices.add(i)

        if strict_pool_indices is not None:
            candidate_indices &= strict_pool_indices

        if not candidate_indices:
            if len(self._shared_query_cache) >= 512:
                self._shared_query_cache.clear()
            self._shared_query_cache[q_clean] = {}
            return {}

        scores = self.cat.hybrid_scores(q_clean)
        fallback_hits: Dict[int, float] = {}
        for i in candidate_indices:
            raw_hit = q_raw_low in self._prod_raw_hay[i]
            fallback_hits[i] = float(scores[i]) + (2.0 if raw_hit else 0.0)
        if len(self._shared_query_cache) >= 512:
            self._shared_query_cache.clear()
        self._shared_query_cache[q_clean] = fallback_hits
        return fallback_hits

    def _compute_browse(
        self,
        query: str = "",
        category: Optional[str] = None,
        sub_category: Optional[str] = None,
        brand: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        stock_status: Optional[str] = None,
        in_stock_only: bool = False,
        material: Optional[str] = None,
        colour: Optional[str] = None,
        size: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
        sort_by: str = "relevance",
        limit: int = 24,
        offset: int = 0,
    ) -> Tuple[int, List[Dict[str, Any]], Dict[str, Any]]:
        """Core browse & facet calculation over precomputed product metadata."""
        q_clean = (query or "").strip()
        shared_query_scores: Optional[Dict[int, float]] = self.match_query_shared(q_clean) if q_clean else None

        cat_target = (category or "").strip().lower()
        sub_target = (sub_category or "").strip().lower()
        brand_target = (brand or "").strip().lower()
        stock_target = (stock_status or "").strip().lower()
        mat_target = (material or "").strip().lower()
        col_target = (colour or "").strip().lower()
        size_target = (size or "").strip().lower()

        cat_counts: Counter = Counter()
        sub_counts: Counter = Counter()
        brand_counts: Counter = Counter()
        mat_counts: Counter = Counter()
        col_counts: Counter = Counter()
        size_counts: Counter = Counter()
        context_prices: List[int] = []

        mat_display: Dict[str, str] = {}
        size_display: Dict[str, str] = {}
        col_display: Dict[str, str] = {}

        matched: List[Tuple[float, Dict[str, Any]]] = []
        if shared_query_scores is not None:
            iter_pairs = shared_query_scores.items()
        else:
            iter_pairs = ((idx, 0.0) for idx in range(len(self.cat.products)))

        for i, sc in iter_pairs:
            p = self.cat.products[i]
            (
                p_cat,
                p_cat_low,
                p_sub,
                p_sub_low,
                p_brand,
                p_brand_low,
                p_stock,
                p_price_int,
                p_col,
                p_col_low,
                p_mats,
                p_mats_low,
                p_sizes,
                p_sizes_low,
            ) = self._prod_meta[i]

            m_cat = (not cat_target) or (p_cat_low == cat_target)
            m_sub = (not sub_target) or (p_sub_low == sub_target)
            m_brand = (not brand_target) or (p_brand_low == brand_target)
            if min_price is None and max_price is None:
                m_price = True
            elif p_price_int is None:
                m_price = False
            else:
                m_price = (min_price is None or p_price_int >= min_price) and (max_price is None or p_price_int <= max_price)

            m_stock = (not stock_target or p_stock == stock_target) and (not in_stock_only or p_stock != "out_of_stock")
            m_mat = (not mat_target) or (mat_target in p_mats_low)
            m_col = (not col_target) or (p_col_low == col_target)
            m_size = (not size_target) or (size_target in p_sizes_low)

            m_attrs = True
            if attributes:
                attrs = p.get("attributes") or {}
                for ak, av in attributes.items():
                    if av is None or av == "":
                        continue
                    if ak not in attrs or str(attrs[ak]).strip().lower() != str(av).strip().lower():
                        m_attrs = False
                        break

            base_ok = m_stock and m_attrs
            if base_ok:
                if m_sub and m_brand and m_price and m_mat and m_col and m_size and p_cat:
                    cat_counts[p_cat] += 1
                if m_cat and m_brand and m_price and m_mat and m_col and m_size and p_sub:
                    sub_counts[p_sub] += 1
                if m_cat and m_sub and m_price and m_mat and m_col and m_size and p_brand:
                    brand_counts[p_brand] += 1
                if m_cat and m_sub and m_brand and m_mat and m_col and m_size and p_price_int is not None:
                    context_prices.append(p_price_int)
                if m_cat and m_sub and m_brand and m_price and m_col and m_size:
                    for m in p_mats:
                        ml = m.lower()
                        mat_display.setdefault(ml, m)
                        mat_counts[ml] += 1
                if m_cat and m_sub and m_brand and m_price and m_mat and m_size and p_col:
                    col_display.setdefault(p_col_low, p_col_low)
                    col_counts[p_col_low] += 1
                if m_cat and m_sub and m_brand and m_price and m_mat and m_col:
                    for s in p_sizes:
                        sl = s.lower()
                        size_display.setdefault(sl, s)
                        size_counts[sl] += 1

            if base_ok and m_cat and m_sub and m_brand and m_price and m_mat and m_col and m_size:
                matched.append((sc, p))

        if sort_by == "price_asc":
            matched.sort(key=lambda t: (int(t[1]["price_inr"]), -t[0], t[1].get("product_id") or ""))
        elif sort_by == "price_desc":
            matched.sort(key=lambda t: (-int(t[1]["price_inr"]), -t[0], t[1].get("product_id") or ""))
        elif sort_by == "rating_desc":
            matched.sort(key=lambda t: (-(t[1]["rating"] or 0.0), -int(t[1]["review_count"]), t[1].get("product_id") or ""))
        else:
            matched.sort(key=lambda t: (-t[0], int(t[1]["price_inr"]), t[1].get("product_id") or ""))

        total = len(matched)
        page = [t[1] for t in matched[offset : offset + limit]]

        def _opts(counter: Counter, display_map: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
            items = [
                {"value": display_map[k] if display_map else k, "count": cnt}
                for k, cnt in counter.items()
            ]
            items.sort(key=lambda x: str(x["value"]).lower())
            return items

        cat_opts = _opts(cat_counts)
        sub_opts = _opts(sub_counts)
        brand_opts = _opts(brand_counts)
        mat_opts = _opts(mat_counts, mat_display)
        col_opts = _opts(col_counts, col_display)
        size_opts = _opts(size_counts, size_display)

        facets = {
            "total_products": len(self.cat.products),
            "categories": [o["value"] for o in cat_opts],
            "sub_categories": [o["value"] for o in sub_opts],
            "brands": [o["value"] for o in brand_opts],
            "materials": [o["value"] for o in mat_opts],
            "colours": [o["value"] for o in col_opts],
            "sizes": [o["value"] for o in size_opts],
            "category_options": cat_opts,
            "sub_category_options": sub_opts,
            "brand_options": brand_opts,
            "material_options": mat_opts,
            "colour_options": col_opts,
            "size_options": size_opts,
            "price_min": min(context_prices) if context_prices else self.cat.global_price_min,
            "price_max": max(context_prices) if context_prices else self.cat.global_price_max,
            "global_price_min": self.cat.global_price_min,
            "global_price_max": self.cat.global_price_max,
        }
        return total, page, facets

    def browse_with_facets(
        self,
        query: str = "",
        category: Optional[str] = None,
        sub_category: Optional[str] = None,
        brand: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        stock_status: Optional[str] = None,
        in_stock_only: bool = False,
        material: Optional[str] = None,
        colour: Optional[str] = None,
        size: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
        sort_by: str = "relevance",
        limit: int = 24,
        offset: int = 0,
    ) -> Tuple[int, List[Dict[str, Any]], Dict[str, Any]]:
        """Structured full-catalogue browser powered by the shared query retrieval engine & dynamic facets."""
        if (
            self._default_facets is not None
            and not (query or "").strip()
            and not category
            and not sub_category
            and not brand
            and min_price is None
            and max_price is None
            and not stock_status
            and not in_stock_only
            and not material
            and not colour
            and not size
            and not attributes
        ):
            sorted_list = self._default_sorted_by.get(sort_by) or self._default_sorted_by["relevance"]
            return len(sorted_list), sorted_list[offset : offset + limit], self._default_facets

        return self._compute_browse(
            query=query,
            category=category,
            sub_category=sub_category,
            brand=brand,
            min_price=min_price,
            max_price=max_price,
            stock_status=stock_status,
            in_stock_only=in_stock_only,
            material=material,
            colour=colour,
            size=size,
            attributes=attributes,
            sort_by=sort_by,
            limit=limit,
            offset=offset,
        )

    def browse_catalogue(
        self,
        query: str = "",
        category: Optional[str] = None,
        sub_category: Optional[str] = None,
        brand: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        stock_status: Optional[str] = None,
        in_stock_only: bool = False,
        material: Optional[str] = None,
        colour: Optional[str] = None,
        size: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
        sort_by: str = "relevance",
        limit: int = 24,
        offset: int = 0,
    ) -> Tuple[int, List[Dict[str, Any]]]:
        """Structured catalogue browser for Component 3 Product Discovery UI."""
        total, page, _ = self.browse_with_facets(
            query=query,
            category=category,
            sub_category=sub_category,
            brand=brand,
            min_price=min_price,
            max_price=max_price,
            stock_status=stock_status,
            in_stock_only=in_stock_only,
            material=material,
            colour=colour,
            size=size,
            attributes=attributes,
            sort_by=sort_by,
            limit=limit,
            offset=offset,
        )
        return total, page
