"""Catalogue Loader & Hybrid Vector/Lexical Index for NOCAP CART."""
from __future__ import annotations

import base64
import csv
import io
import json
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.schemas import ProductOut


_GLUED_UNIT_RE = re.compile(
    r"(?<![a-z0-9])(\d+(?:\.\d+)?)(mm|cm|ml|mah|kg|gm|grams?|ltr|litres?|liters?|inch|watts?|pcs|pack|ft)\b"
)
_GLUED_SINGLE_UNIT_RE = re.compile(r"(?<![a-z0-9])(\d+(?:\.\d+)?)(l|w)\b")
_GLUED_GRAM_RE = re.compile(r"(?<![a-z0-9])(\d+(?:\.\d+)?)g\b(?!\s*(?:phone|mobile|network|lte|sim|router))")


def split_glued_units(text: str) -> str:
    """Separate numeric values from attached measurement units (e.g., 5mm -> 5 mm, 1.5l -> 1.5 l)."""
    out = _GLUED_UNIT_RE.sub(r"\1 \2", text)
    out = _GLUED_SINGLE_UNIT_RE.sub(r"\1 \2", out)
    out = _GLUED_GRAM_RE.sub(r"\1 g", out)
    return out


def norm_str(text: str) -> str:
    base = re.sub(r"[^a-z0-9.\s]+", " ", (text or "").lower().replace("-", " "))
    base = split_glued_units(base)
    return re.sub(r"\s+", " ", base).strip()


def compact_str(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def extract_product_line(title: str, brand: str) -> str:
    """Extract the brand + product line prefix before category/variant words."""
    words = title.split()
    if len(words) >= 3 and re.match(r"^(?:[A-Z]\d+|\d+)$", words[2]):
        return " ".join(words[:3])
    if len(words) >= 2:
        return " ".join(words[:2])
    return title


MATERIAL_ATTR_KEYS = (
    "material",
    "upper_material",
    "sole_material",
    "plate_material",
    "blade_material",
    "handle_material",
)

SIZE_ATTR_KEYS = (
    "sizes",
    "size",
    "luggage_size",
    "bed_size",
    "paper_size",
    "bat_size",
    "ball_size",
)


def extract_product_materials(attrs: Dict[str, Any]) -> List[str]:
    """Collect distinct non-empty material descriptors across category-specific attribute keys."""
    seen: Set[str] = set()
    out: List[str] = []
    for key in MATERIAL_ATTR_KEYS:
        raw = attrs.get(key)
        if raw is None or raw == "":
            continue
        vals = raw if isinstance(raw, list) else [raw]
        for v in vals:
            s = str(v).strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s)
    return out


def extract_product_sizes(attrs: Dict[str, Any]) -> List[str]:
    """Collect distinct non-empty size values across scalar and list size attributes."""
    seen: Set[str] = set()
    out: List[str] = []
    for key in SIZE_ATTR_KEYS:
        raw = attrs.get(key)
        if raw is None or raw == "":
            continue
        vals = raw if isinstance(raw, list) else [raw]
        for v in vals:
            s = str(v).strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s)
    return out


class CatalogueIndex:
    """In-memory grounded index built strictly from Supabase products or official catalogue.csv."""

    def __init__(self, products: List[Dict[str, Any]], source_name: str):
        self.source_name = source_name
        self.products: List[Dict[str, Any]] = products
        self.by_id: Dict[str, Dict[str, Any]] = {
            p["product_id"].strip(): p
            for p in products
            if isinstance(p.get("product_id"), str) and p["product_id"].strip()
        }

        self.brands: Set[str] = {(p.get("brand") or "").strip() for p in products if (p.get("brand") or "").strip()}
        self.categories: Set[str] = {(p.get("category") or "").strip() for p in products if (p.get("category") or "").strip()}
        self.sub_categories: Set[str] = {(p.get("sub_category") or "").strip() for p in products if (p.get("sub_category") or "").strip()}
        self.colours: Set[str] = set()
        self.materials: Set[str] = set()
        self.sizes: Set[str] = set()
        self.product_lines: Dict[str, List[str]] = {}

        prices = [int(p["price_inr"]) for p in products if p.get("price_inr") is not None]
        self.global_price_min: int = min(prices) if prices else 0
        self.global_price_max: int = max(prices) if prices else 0

        # Canonical compact lookups for typo / split-word repair
        self.brand_by_compact: Dict[str, str] = {}
        for b in self.brands:
            self.brand_by_compact[compact_str(b)] = b

        self.line_by_compact: Dict[str, str] = {}
        self.known_vocab: Set[str] = set()
        self.subcat_attribute_keys: Dict[str, Set[str]] = {}
        self.category_attribute_keys: Dict[str, Set[str]] = {}

        corpus: List[str] = []
        self.product_tokens: List[Set[str]] = []

        for p in products:
            attrs = p.get("attributes") or {}
            if isinstance(attrs, str):
                attrs = json.loads(attrs)
                p["attributes"] = attrs

            colour_val = str(attrs.get("colour") or "").strip()
            if colour_val:
                self.colours.add(colour_val.lower())

            mats = extract_product_materials(attrs)
            p["_materials"] = mats
            p["_materials_low"] = {m.lower() for m in mats}
            for m in mats:
                self.materials.add(m)

            szs = extract_product_sizes(attrs)
            p["_sizes"] = szs
            p["_sizes_low"] = {s.lower() for s in szs}
            for s in szs:
                self.sizes.add(s)

            line = extract_product_line(p["title"], p["brand"])
            p["_product_line"] = line
            if isinstance(p.get("product_id"), str) and p["product_id"].strip():
                self.product_lines.setdefault(line, []).append(p["product_id"].strip())
            self.line_by_compact[compact_str(line)] = line

            # Also track line without brand (e.g. "Chandni", "Utsav", "Dhoop")
            line_no_brand = line[len(p["brand"]) :].strip() if line.lower().startswith(p["brand"].lower()) else line
            p["_line_short"] = line_no_brand

            attr_strs: List[str] = []
            sub_keys = self.subcat_attribute_keys.setdefault(p["sub_category"], set())
            cat_keys = self.category_attribute_keys.setdefault(p["category"], set())
            for k, v in attrs.items():
                is_empty = (
                    v is None
                    or (isinstance(v, str) and v.strip() == "")
                    or (isinstance(v, (list, dict)) and len(v) == 0)
                )
                if not is_empty:
                    sub_keys.add(k)
                    cat_keys.add(k)
                if isinstance(v, list):
                    attr_strs.extend(str(x) for x in v)
                elif isinstance(v, bool):
                    if v:
                        attr_strs.append(k.replace("_", " "))
                else:
                    attr_strs.append(str(v))

            # IMPORTANT: Index ONLY structured metadata (title, brand, sub_category, category, attributes).
            # Exclude description from primary search corpus so marketing copy like "instant noodles"
            # inside a kettle description never falsely matches food queries.
            doc_text = f"{p['title']} {p['brand']} {p['sub_category']} {p['category']} " + " ".join(attr_strs)
            corpus.append(doc_text.lower())

            toks = set(norm_str(doc_text).split())
            self.product_tokens.append(toks)
            self.known_vocab |= toks

        self.word_vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            token_pattern=r"(?u)\b[a-z0-9.]+\b",
            sublinear_tf=True,
        )
        self.char_vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            sublinear_tf=True,
        )
        self.word_matrix = self.word_vectorizer.fit_transform(corpus) if corpus else None
        self.char_matrix = self.char_vectorizer.fit_transform(corpus) if corpus else None

    @classmethod
    def from_csv(cls, csv_path: Path) -> "CatalogueIndex":
        products: List[Dict[str, Any]] = []
        with open(csv_path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                price = int(row["price_inr"])
                mrp = int(row["mrp_inr"])
                raw_rating = (row.get("rating") or "").strip()
                attrs = json.loads(row["attributes"]) if row.get("attributes") else {}
                raw_pid = (row.get("product_id") or "").strip()
                products.append(
                    {
                        "product_id": raw_pid or None,
                        "title": row["title"].strip(),
                        "brand": row["brand"].strip(),
                        "category": row["category"].strip(),
                        "sub_category": row["sub_category"].strip(),
                        "description": row["description"].strip(),
                        "price_inr": price,
                        "mrp_inr": mrp,
                        "discount_inr": mrp - price,
                        "stock_status": row["stock_status"].strip(),
                        "rating": None if raw_rating == "" else round(float(raw_rating), 1),
                        "review_count": int(row["review_count"]),
                        "attributes": attrs,
                        "retailer_url": None,
                    }
                )
        return cls(products, source_name=f"csv:{csv_path}")

    @classmethod
    def from_db_rows(cls, rows: List[Dict[str, Any]]) -> "CatalogueIndex":
        products: List[Dict[str, Any]] = []
        for r in rows:
            price = int(r["price_inr"])
            mrp = int(r["mrp_inr"])
            rating = None if r.get("rating") is None else float(r["rating"])
            attrs = r.get("attributes") or {}
            if isinstance(attrs, str):
                attrs = json.loads(attrs)
            raw_pid = r.get("product_id")
            clean_pid = raw_pid.strip() if isinstance(raw_pid, str) and raw_pid.strip() else None
            products.append(
                {
                    "product_id": clean_pid,
                    "title": r["title"],
                    "brand": r["brand"],
                    "category": r["category"],
                    "sub_category": r["sub_category"],
                    "description": r["description"],
                    "price_inr": price,
                    "mrp_inr": mrp,
                    "discount_inr": mrp - price,
                    "stock_status": r["stock_status"],
                    "rating": rating,
                    "review_count": int(r["review_count"]),
                    "attributes": attrs,
                    "retailer_url": r.get("retailer_url"),
                }
            )
        return cls(products, source_name="supabase:products")

    @staticmethod
    def to_product_out(
        p: Dict[str, Any],
        verification: Optional[Dict[str, Any]] = None,
        match_explanation: Optional[Dict[str, Any]] = None,
    ) -> ProductOut:
        price = int(p["price_inr"])
        mrp = int(p["mrp_inr"])
        disc = mrp - price
        disc_pct = round((disc / mrp) * 100.0, 1) if mrp > 0 and disc > 0 else 0.0
        raw_pid = p.get("product_id")
        clean_pid = raw_pid.strip() if isinstance(raw_pid, str) and raw_pid.strip() else None
        return ProductOut(
            product_id=clean_pid,
            title=p["title"],
            brand=p["brand"],
            category=p["category"],
            sub_category=p["sub_category"],
            description=p["description"],
            price_inr=price,
            mrp_inr=mrp,
            discount_inr=disc,
            discount_percent=disc_pct,
            stock_status=p["stock_status"],
            rating=p.get("rating"),
            review_count=int(p.get("review_count", 0)),
            attributes=p.get("attributes") or {},
            retailer_url=p.get("retailer_url"),
            verification=verification,
            match_explanation=match_explanation,
        )

    def hybrid_scores(self, query: str) -> np.ndarray:
        if not self.products:
            return np.array([])
        q_low = norm_str(query)
        q_vec_w = self.word_vectorizer.transform([q_low])
        q_vec_c = self.char_vectorizer.transform([q_low])
        w_sim = (self.word_matrix @ q_vec_w.T).toarray().ravel()
        c_sim = (self.char_matrix @ q_vec_c.T).toarray().ravel()
        return 0.65 * w_sim + 0.35 * c_sim

    def verify_term_in_catalogue(self, terms: List[str]) -> Dict[str, Any]:
        """Verify across all 5,000 products whether terms appear in categories, titles, attributes, or descriptions."""
        title_hits = 0
        subcat_hits = 0
        desc_hits = 0
        matched_subs: Set[str] = set()
        patterns = [re.compile(rf"\b{re.escape(t.lower())}\b") for t in terms if t]
        if not patterns:
            return {
                "total_checked": len(self.products),
                "categories_checked": len(self.categories),
                "subcat_hits": 0,
                "title_hits": 0,
                "desc_hits": 0,
                "matched_subcategories": [],
            }
        for p in self.products:
            sub_val = p["sub_category"]
            s_low = sub_val.lower()
            c_low = p["category"].lower()
            t_low = p["title"].lower()
            d_low = p["description"].lower()
            if any(pat.search(s_low) or pat.search(c_low) for pat in patterns):
                subcat_hits += 1
                matched_subs.add(sub_val)
            if any(pat.search(t_low) for pat in patterns):
                title_hits += 1
                matched_subs.add(sub_val)
            if any(pat.search(d_low) for pat in patterns):
                desc_hits += 1
        return {
            "total_checked": len(self.products),
            "categories_checked": len(self.categories),
            "subcat_hits": subcat_hits,
            "title_hits": title_hits,
            "desc_hits": desc_hits,
            "matched_subcategories": sorted(matched_subs),
        }


def decode_dataset_b64_bytes(raw_b64: str | bytes) -> bytes:
    """Decode standard or URL-safe Base64 dataset content while fixing missing/extra padding."""
    text = raw_b64.decode("utf-8", errors="ignore") if isinstance(raw_b64, (bytes, bytearray)) else str(raw_b64)
    text = text.strip()
    if text.startswith("data:") and ";base64," in text[:128]:
        text = text.split(";base64,", 1)[1]
    clean = re.sub(r"\s+", "", text).replace("-", "+").replace("_", "/").rstrip("=")
    if not clean:
        raise ValueError("Empty dataset.b64 payload.")
    pad_len = (-len(clean)) % 4
    if pad_len == 1:
        raise ValueError("Malformed Base64 dataset length (mod 4 == 1).")
    return base64.b64decode(clean + ("=" * pad_len), validate=True)


def extract_dataset_b64_to_dir(b64_source: str | Path, target_dir: Optional[Path] = None) -> Path:
    """Safely decode dataset.b64 ZIP archive into a directory containing catalogue.csv and policy.md."""
    out_dir = target_dir or (Path(tempfile.gettempdir()) / "nocap_cart_dataset")
    out_dir.mkdir(parents=True, exist_ok=True)
    cat_out = out_dir / "catalogue.csv"
    pol_out = out_dir / "policy.md"

    raw_payload: str | bytes
    if isinstance(b64_source, Path) or (isinstance(b64_source, str) and len(b64_source) < 512 and Path(b64_source).is_file()):
        raw_payload = Path(b64_source).read_bytes()
    else:
        raw_payload = b64_source

    zip_bytes = decode_dataset_b64_bytes(raw_payload)
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            member_name = Path(info.filename).name
            if member_name in ("catalogue.csv", "policy.md"):
                dest = out_dir / member_name
                dest.write_bytes(zf.read(info.filename))

    if not cat_out.is_file() or not pol_out.is_file():
        raise FileNotFoundError("Decoded dataset.b64 archive did not contain catalogue.csv and policy.md.")
    return out_dir
