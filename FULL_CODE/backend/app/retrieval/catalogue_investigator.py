"""Global Catalogue Information Investigator & 3-State Evidence Classifier.

Investigates ALL relevant fields of a catalogue product record before deciding:
  1. product_id, title, brand, category, sub_category
  2. all structured attributes (158+ keys across all 10 categories)
  3. full product description

Returns one of three strict evidence states:
  - "verified": Explicitly supported by structured attribute / top-level field / exact title or description statement.
  - "partially_verified": Related evidence or description clue exists, but the exact requested feature cannot be conclusively confirmed.
  - "not_verified": No reliable supporting evidence found in any catalogue field.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from rapidfuzz import fuzz

from app.retrieval.attribute_engine import KNOWN_ATTRIBUTE_KEYS, TOP_LEVEL_FIELDS, AttributeEngine
from app.retrieval.multilingual import normalize_multilingual_query


# Synonyms / descriptive clue patterns to inspect inside title & description
# tuple: (query_pattern, exact_desc_patterns, related_partial_patterns, feature_label)
DESCRIPTION_CLUE_RULES: List[Tuple[re.Pattern[str], List[re.Pattern[str]], List[re.Pattern[str]], str]] = [
    (
        re.compile(r"\b(?:active\s+noise\s+cancel\w*|noise\s+cancel\w*|anc)\b", re.I),
        [re.compile(r"\bactive\s+noise\s+cancel\w*\b|\banc\b", re.I)],
        [re.compile(r"\bnoise\s+(?:reduction|isolat\w*|shield\w*)\b|\bpassive\s+noise\b", re.I)],
        "Active Noise Cancellation",
    ),
    (
        re.compile(r"\b(?:water\s*proof|waterproof)\b", re.I),
        [re.compile(r"\bwater[- ]?proof\b|\bipx[78]\b|\bip6[78]\b", re.I)],
        [re.compile(r"\bwater[- ]?resistant\b|\bsplash[- ]?proof\b|\bsplash[- ]?resistant\b|\bsweat[- ]?resistant\b|\bwater[- ]?repellent\b|\bipx[1-6]\b", re.I)],
        "Waterproofing",
    ),
    (
        re.compile(r"\b(?:water\s*resistant|ipx\d+)\b", re.I),
        [re.compile(r"\bwater[- ]?resistant\b|\bwater[- ]?proof\b|\bipx\d+\b", re.I)],
        [re.compile(r"\bsplash[- ]?proof\b|\bsplash[- ]?resistant\b|\bsweat[- ]?resistant\b|\bwater[- ]?repellent\b", re.I)],
        "Water Resistance",
    ),
    (
        re.compile(r"\bfast\s*charg\w*\b|\bquick\s*charg\w*\b", re.I),
        [re.compile(r"\bfast\s*charg\w*\b|\bquick\s*charg\w*\b|\bpd\s+charg\w*\b", re.I)],
        [re.compile(r"\btype[- ]?c\b|\busb[- ]?c\b|\bcharging\b", re.I)],
        "Fast Charging",
    ),
    (
        re.compile(r"\btelescopic\s*handle\b", re.I),
        [re.compile(r"\btelescopic\s*handle\b", re.I)],
        [],
        "Telescopic Handle",
    ),
    (
        re.compile(r"\bnumber\s*lock\b|\btsa\s*lock\b", re.I),
        [re.compile(r"\bnumber\s*lock\b|\btsa\s*lock\b", re.I)],
        [],
        "Lock Feature",
    ),
    (
        re.compile(r"\bremovable\s*crumb\s*tray\b|\bcumb\s*tray\b", re.I),
        [re.compile(r"\bremovable\s*crumb\s*tray\b", re.I)],
        [],
        "Removable Crumb Tray",
    ),
    (
        re.compile(r"\bcushioned\b", re.I),
        [re.compile(r"\bcushioned\b", re.I)],
        [],
        "Cushioning",
    ),
    (
        re.compile(r"\bfingerprint\b", re.I),
        [re.compile(r"\bfingerprint\s*(?:sensor|scanner|unlock|lock)\b", re.I)],
        [re.compile(r"\bbiometric\b", re.I)],
        "Fingerprint Sensor",
    ),
]


def _extract_sentences(text: str, pattern: re.Pattern[str]) -> List[str]:
    sentences = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [s.strip() for s in sentences if s.strip() and pattern.search(s)]


def find_dynamic_attribute_keys(product: Dict[str, Any], query: str) -> List[str]:
    """Dynamically match natural-language query tokens against any attribute key on this product."""
    attrs = product.get("attributes") or {}
    if not attrs:
        return []

    q_low = normalize_multilingual_query(query).lower()
    q_words = [w for w in re.findall(r"[a-z0-9]+", q_low) if len(w) >= 3]
    matched: List[Tuple[int, str]] = []

    for key in attrs.keys():
        key_words = [w for w in key.lower().split("_") if len(w) >= 2]
        human_label = KNOWN_ATTRIBUTE_KEYS.get(key, key.replace("_", " ")).lower()
        human_words = [w for w in re.findall(r"[a-z0-9]+", human_label) if len(w) >= 2]

        # Exact multi-word phrase match
        phrase = " ".join(key_words)
        if phrase and phrase in q_low:
            matched.append((100, key))
            continue
        if human_label and human_label in q_low:
            matched.append((98, key))
            continue

        # Meaningful token overlap or typo-tolerant fuzz match
        overlap = sum(1 for kw in set(key_words + human_words) if len(kw) >= 4 and kw in q_words)
        if overlap >= 1:
            matched.append((80 + overlap * 5, key))
            continue

        for qw in q_words:
            if len(qw) < 5:
                continue
            for kw in set(key_words + human_words):
                if len(kw) >= 5 and fuzz.ratio(qw, kw) >= 88:
                    matched.append((75, key))
                    break

    matched.sort(key=lambda t: (-t[0], t[1]))
    return [k for _, k in matched]


def investigate_product_evidence(
    product: Dict[str, Any],
    query: str,
    requested_keys: Optional[List[str]] = None,
    primary_check: Optional[Any] = None,
) -> Dict[str, Any]:
    """Investigate all fields of `product` and classify evidence as verified / partially_verified / not_verified."""
    query = normalize_multilingual_query(query)
    fields_searched = [
        "product_id",
        "title",
        "brand",
        "category",
        "sub_category",
        "attributes",
        "description",
    ]
    verified_evidence: List[str] = []
    related_clues: List[str] = []
    unavailable_details: List[str] = []

    pid = product.get("product_id", "")
    title = product.get("title", "")
    desc = product.get("description", "")
    attrs = product.get("attributes") or {}

    # 1. Inspect primary structured attribute check if available
    if primary_check is not None:
        if primary_check.present:
            verified_evidence.append(f"attributes.{primary_check.key} = {primary_check.value!r} ({primary_check.explanation})")
            return {
                "evidence_status": "verified",
                "product_id": pid,
                "fields_searched": fields_searched,
                "verified_evidence": verified_evidence,
                "related_clues": related_clues,
                "unavailable_details": unavailable_details,
                "summary": primary_check.explanation,
            }
        unavailable_details.append(primary_check.explanation)

    # 2. Check any requested structured keys or dynamically matched attribute keys
    candidate_keys = list(requested_keys or [])
    for dk in find_dynamic_attribute_keys(product, query):
        if dk not in candidate_keys:
            candidate_keys.append(dk)

    for k in candidate_keys:
        present, val = AttributeEngine.get_field(product, k)
        if present:
            label = KNOWN_ATTRIBUTE_KEYS.get(k, TOP_LEVEL_FIELDS.get(k, k.replace("_", " ").title()))
            verified_evidence.append(f"{label} ({k}): {val}")

    # 3. Search title & description using structured clue rules + query keyword matching
    for q_rx, exact_rxs, partial_rxs, feat_label in DESCRIPTION_CLUE_RULES:
        if not q_rx.search(query):
            continue
        for erx in exact_rxs:
            hits = _extract_sentences(f"{title}. {desc}", erx)
            if hits:
                verified_evidence.append(f"Description/Title confirms {feat_label}: \"{hits[0]}\"")
        if not verified_evidence:
            for prx in partial_rxs:
                hits = _extract_sentences(f"{title}. {desc}", prx)
                if hits:
                    related_clues.append(f"Related clue in description ({feat_label} not explicitly confirmed): \"{hits[0]}\"")

    # 4. General description phrase investigation when structured attributes lacked a key
    if not verified_evidence and not related_clues and desc:
        q_tokens = [
            t for t in re.findall(r"[a-z0-9]{4,}", query.lower())
            if t not in {
                "what", "which", "does", "have", "this", "product", "item", "about",
                "with", "from", "made", "available", "support", "features", "feature",
                "tell", "please", "check", "verify", "suitable", "compatible", "contain",
                "kya", "hai", "kitna", "kitni", "kitne", "isme", "inme", "milta", "milti",
                "milega", "hota", "nahi", "wala", "wali", "chahiye", "mujhe", "batao", "karo",
            }
        ]
        if q_tokens:
            desc_hits = []
            for s in re.split(r"(?<=[.!?])\s+", desc.strip()):
                s_low = s.lower()
                hit_count = sum(1 for t in q_tokens if re.search(rf"\b{re.escape(t)}\b", s_low))
                if hit_count >= min(2, len(q_tokens)) and hit_count >= 1:
                    desc_hits.append((hit_count, s.strip()))
            if desc_hits:
                desc_hits.sort(key=lambda x: -x[0])
                top_hits, top_sent = desc_hits[0]
                if top_hits == len(q_tokens) and len(q_tokens) >= 2:
                    verified_evidence.append(f"Description evidence: \"{top_sent}\"")
                elif len(q_tokens) == 1 and re.search(rf"\b{re.escape(q_tokens[0])}\b", top_sent.lower()):
                    verified_evidence.append(f"Description mentions '{q_tokens[0]}': \"{top_sent}\"")
                else:
                    related_clues.append(f"Related description detail: \"{top_sent}\"")

    # 5. Special partial check for laptop_compartment without fits_laptop_upto_in or water_resistant without waterproof
    if primary_check is not None and not primary_check.present:
        if primary_check.key == "fits_laptop_upto_in" and attrs.get("laptop_compartment") is True:
            related_clues.append("Structured attribute confirms laptop_compartment = True, but fits_laptop_upto_in is not specified.")
        if primary_check.key == "noise_cancellation" and any(k in attrs for k in ("has_mic", "bluetooth_version", "driver_size_mm")):
            # Only treat description clues as partial noise-cancellation evidence, not unrelated mic
            pass

    if verified_evidence and not unavailable_details:
        status = "verified"
        summary = " | ".join(verified_evidence[:2])
    elif verified_evidence and unavailable_details:
        status = "partially_verified"
        summary = f"Partially verified: {verified_evidence[0]} — however, {unavailable_details[0]}"
    elif related_clues:
        status = "partially_verified"
        summary = f"{related_clues[0]}"
    else:
        status = "not_verified"
        summary = unavailable_details[0] if unavailable_details else "No supporting evidence found in catalogue fields or description."

    return {
        "evidence_status": status,
        "product_id": pid,
        "fields_searched": fields_searched,
        "verified_evidence": verified_evidence,
        "related_clues": related_clues,
        "unavailable_details": unavailable_details,
        "summary": summary,
    }
