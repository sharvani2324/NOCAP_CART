"""Dynamic Catalogue Vocabulary Biasing & Spoken Transcript Normalization."""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Set, Tuple

from rapidfuzz import fuzz

from app.retrieval.catalogue_loader import CatalogueIndex, compact_str

SPOKEN_NUMBER_WORDS: Dict[str, int] = {
    "zero": 0,
    "one": 1,
    "ek": 1,
    "two": 2,
    "do": 2,
    "three": 3,
    "teen": 3,
    "four": 4,
    "char": 4,
    "five": 5,
    "paanch": 5,
    "panch": 5,
    "six": 6,
    "chhah": 6,
    "cheh": 6,
    "seven": 7,
    "saat": 7,
    "eight": 8,
    "aath": 8,
    "nine": 9,
    "nau": 9,
    "ten": 10,
    "das": 10,
    "eleven": 11,
    "twelve": 12,
    "fifteen": 15,
    "twenty": 20,
    "bees": 20,
    "twenty five": 25,
    "thirty": 30,
    "tees": 30,
    "forty": 40,
    "chalis": 40,
    "fifty": 50,
    "pachas": 50,
    "sixty": 60,
    "saath": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}

SCALE_MULTIPLIERS: Dict[str, int] = {
    "hundred": 100,
    "sau": 100,
    "thousand": 1000,
    "hazar": 1000,
    "hazaar": 1000,
    "lakh": 100000,
    "lac": 100000,
}

COMMON_LANGUAGE_WORDS: Set[str] = {
    "find", "search", "show", "open", "compare", "tell", "about", "what", "which",
    "where", "when", "with", "under", "below", "above", "over", "between", "from",
    "this", "that", "these", "those", "product", "products", "discovery", "assistant",
    "home", "page", "section", "price", "warranty", "return", "policy", "delivery",
    "shipping", "free", "rupees", "rupay", "inr", "thick", "thickness", "long",
    "battery", "life", "wired", "wireless", "bluetooth", "cotton", "black", "blue",
    "white", "green", "pink", "grey", "gray", "red", "best", "good", "cheapest",
    "cheap", "shirt", "shirts", "jeans", "shoe", "shoes", "phone", "phones", "laptop",
    "laptops", "kettle", "kettles", "headphone", "headphones", "earbuds", "earphones",
    "watch", "watches", "yoga", "curtain", "curtains", "bottle", "bottles", "bag", "bags",
    "mujhe", "dikhao", "kholo", "karo", "batao", "kaise", "kaisa", "kya",
    "hai", "hain", "ke", "ka", "ki", "aur", "mein", "andar", "neeche", "up", "to",
    "me", "for", "and", "or", "the", "a", "an", "of", "in", "on", "is", "are", "two",
}

UNIT_NORMALIZATIONS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*(?:millimeters?|millimetres?|mm)\b", re.I), r"\1 mm"),
    (re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*(?:centimeters?|centimetres?|cm)\b", re.I), r"\1 cm"),
    (re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*(?:liters?|litres?|ltr|l)\b", re.I), r"\1 litre"),
    (re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*(?:milliliters?|millilitres?|ml)\b", re.I), r"\1 ml"),
    (re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*(?:kilograms?|kg)\b", re.I), r"\1 kg"),
    (re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*(?:grams?|gm)\b", re.I), r"\1 g"),
    (re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*(?:mah)\b", re.I), r"\1 mAh"),
    (re.compile(r"\b(?:m\s*a\s*h|milliampere\s*hours?)\b", re.I), "mAh"),
    (re.compile(r"\b(?:u\s*s\s*b\s*c|usb\s+type\s+c|type\s+c)\b", re.I), "USB-C"),
    (re.compile(r"\byear\s+phones?\b", re.I), "earphones"),
    (re.compile(r"\bair\s+phones?\b", re.I), "earphones"),
    (re.compile(r"\bwire\s+earphones?\b", re.I), "wired earphones"),
    (re.compile(r"\byoga\s+math\b", re.I), "yoga mat"),
)


class CatalogueVoiceVocabulary:
    """Dynamic vocabulary built from loaded CatalogueIndex for Whisper biasing & post-STT alignment."""

    def __init__(self, catalogue: CatalogueIndex):
        self.brands: List[str] = sorted(catalogue.brands)
        self.sub_categories: List[str] = sorted(catalogue.sub_categories)
        self.categories: List[str] = sorted(catalogue.categories)

        # Compact canonical map for split/compound brand or subcategory terms (e.g., "one plus" -> "OnePlus")
        self.compact_map: Dict[str, str] = {}
        self.exact_terms: Set[str] = set()
        for term in [*self.brands, *self.sub_categories, *self.categories]:
            cleaned = term.strip()
            if not cleaned:
                continue
            self.exact_terms.add(cleaned.lower())
            comp = compact_str(cleaned)
            if len(comp) >= 4 and comp not in self.compact_map:
                self.compact_map[comp] = cleaned

        # Distinct catalogue tokens (brands + sub-categories + product lines)
        vocab_tokens: List[str] = []
        seen: Set[str] = set()
        for b in self.brands:
            if b.lower() not in seen:
                seen.add(b.lower())
                vocab_tokens.append(b)
        for sub in self.sub_categories:
            if sub.lower() not in seen:
                seen.add(sub.lower())
                vocab_tokens.append(sub)
        for p in catalogue.products[:400]:
            for w in p.get("title", "").split()[:2]:
                w_clean = re.sub(r"[^A-Za-z0-9\-]", "", w)
                if len(w_clean) >= 4 and w_clean.lower() not in seen:
                    seen.add(w_clean.lower())
                    vocab_tokens.append(w_clean)
            if len(vocab_tokens) >= 140:
                break

        self.bias_tokens: List[str] = [t for t in [*self.brands, *self.sub_categories] if len(t) >= 4]
        nav_terms = [
            "NOCAP CART", "Product Discovery", "Compare Products",
            "wired earphones", "wireless earbuds", "yoga mat",
        ]
        # Keep hotwords compact (<= 380 chars) to maximize Indian brand recall with minimal decoder overhead
        combined_hotwords = [*nav_terms, *self.brands[:35]]
        self.hotwords: str = ", ".join(combined_hotwords)[:380]


def _normalize_spoken_numbers(text: str) -> str:
    """Convert spoken numeric expressions like 'fifty thousand' or '6000' safely."""
    out = text

    # "50 thousand", "2 hazar", "1.5 lakh"
    def _num_plus_scale(m: re.Match[str]) -> str:
        base_str = m.group(1)
        scale = SCALE_MULTIPLIERS[m.group(2).lower()]
        try:
            val = float(base_str) * scale
            return str(int(round(val)))
        except ValueError:
            return m.group(0)

    out = re.sub(
        r"\b(\d+(?:\.\d+)?)\s+(hundred|sau|thousand|hazar|hazaar|lakh|lac)\b",
        _num_plus_scale,
        out,
        flags=re.I,
    )

    # "fifty thousand", "twenty five hundred", "do hazar", "pachas hazar"
    word_num_alt = "|".join(sorted(SPOKEN_NUMBER_WORDS.keys(), key=len, reverse=True))
    scale_alt = "|".join(SCALE_MULTIPLIERS.keys())

    def _word_plus_scale(m: re.Match[str]) -> str:
        num = SPOKEN_NUMBER_WORDS.get(m.group(1).lower())
        scale = SCALE_MULTIPLIERS.get(m.group(2).lower())
        if num is None or scale is None:
            return m.group(0)
        return str(num * scale)

    out = re.sub(
        rf"\b({word_num_alt})\s+({scale_alt})\b",
        _word_plus_scale,
        out,
        flags=re.I,
    )

    # Standalone small measurement words before units (e.g. "six mm", "six millimeter")
    out = re.sub(
        rf"\b({word_num_alt})\s+(mm|millimeters?|millimetres?|cm|litre|litres|liters?|ml|years?|months?|gb)\b",
        lambda m: f"{SPOKEN_NUMBER_WORDS.get(m.group(1).lower(), m.group(1))} {m.group(2)}",
        out,
        flags=re.I,
    )
    return out


def normalize_spoken_transcript(text: str, vocab: Optional[CatalogueVoiceVocabulary] = None) -> str:
    """Normalize units, spoken numbers, and near-exact phonetic brand typos using catalogue context."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return ""

    cleaned = _normalize_spoken_numbers(cleaned)
    for pattern, repl in UNIT_NORMALIZATIONS:
        cleaned = pattern.sub(repl, cleaned)

    if vocab is None:
        return re.sub(r"\s+", " ", cleaned).strip()

    # Join adjacent split words if their concatenation exactly matches a known catalogue brand/category
    words = cleaned.split()
    merged_words: List[str] = []
    i = 0
    while i < len(words):
        if i + 1 < len(words):
            pair_comp = compact_str(words[i] + words[i + 1])
            if pair_comp in vocab.compact_map and words[i].lower() not in COMMON_LANGUAGE_WORDS:
                merged_words.append(vocab.compact_map[pair_comp])
                i += 2
                continue
        merged_words.append(words[i])
        i += 1

    # Conservative phonetic correction for slightly misspelled brand names (only when high similarity)
    final_words: List[str] = []
    for w in merged_words:
        bare = re.sub(r"[^A-Za-z0-9\u0900-\u097F\-]", "", w)
        low = bare.lower()
        if (
            not bare
            or len(bare) < 5
            or low in COMMON_LANGUAGE_WORDS
            or low in vocab.exact_terms
            or bare.isdigit()
        ):
            final_words.append(w)
            continue

        best_match: Optional[str] = None
        best_score = 0.0
        min_ratio = 82.0 if len(low) >= 6 else 85.0
        for candidate in vocab.brands:
            cand_low = candidate.lower()
            if abs(len(cand_low) - len(low)) > 2 or cand_low[:2] != low[:2]:
                continue
            score = fuzz.ratio(low, cand_low)
            if score >= min_ratio and score > best_score:
                best_score = score
                best_match = candidate

        if best_match is not None:
            suffix = w[len(bare):] if w.startswith(bare) else ""
            final_words.append(f"{best_match}{suffix}")
        else:
            final_words.append(w)

    return re.sub(r"\s+", " ", " ".join(final_words)).strip()
