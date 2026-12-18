"""Strict Evidence & Price Integrity Validator mirroring R3 official evaluator rules."""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Set

from app.retrieval.attribute_engine import AttributeEngine
from app.retrieval.catalogue_loader import CatalogueIndex
from app.retrieval.policy_loader import PolicyIndex

CURRENCY_RE = re.compile(
    r"(?:₹|₨|\brs|\binr|\brup(?:ee|ees|aye|aiye|aiya|eya|iya|ye|yon)\b)[\s.:\-]*([0-9][0-9,]*(?:\.[0-9]+)?)(k(?![a-z]))?"
    r"|([0-9][0-9,]*(?:\.[0-9]+)?)(k(?![a-z]))?\s*(?:/-|rs\b\.?|inr\b|rup[aei]\w*)",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(
    r"([0-9][0-9,]*(?:\.[0-9]+)?)(k(?![a-z]))?(\s*(?:w|watt|mm|cm|inch|in|l|ltr|litre|liter|ml|kg|g|mah|"
    r"pcs|pieces?|gb|ton|saal|years?|y|spf|x|tc)\b)?",
    re.IGNORECASE,
)
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
MAX_CITED_PRODUCTS = 10
PRICE_TOLERANCE = 0.5


def _normalise_text(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").translate(DEVANAGARI_DIGITS)


def _num(s: str, k: str | None) -> float:
    v = float(s.replace(",", ""))
    return v * 1000 if k else v


def extract_text_amounts(text: str) -> List[float]:
    out: List[float] = []
    for m in CURRENCY_RE.finditer(_normalise_text(text)):
        if m.group(1):
            out.append(_num(m.group(1), m.group(2)))
        elif m.group(3):
            out.append(_num(m.group(3), m.group(4)))
    return out


def extract_conversation_numbers(conv_texts: List[str]) -> Set[float]:
    nums: Set[float] = set()
    for t in conv_texts:
        for m in NUMBER_RE.finditer(_normalise_text(t)):
            if m.group(3):
                continue
            try:
                nums.add(_num(m.group(1), m.group(2)))
                nums.add(_num(m.group(1), None))
            except ValueError:
                pass
    return nums


class EvidenceValidator:
    """Deterministic post-check guaranteeing zero hallucinated prices and valid citations."""

    def __init__(self, catalogue: CatalogueIndex, policy: PolicyIndex):
        self.cat = catalogue
        self.policy = policy

    def sanitize_and_validate(
        self,
        action: str,
        answer_text: str,
        cited_product_ids: List[str],
        cited_policy_sections: List[str],
        stated_prices: List[Dict[str, Any]],
        stated_facts: List[Dict[str, Any]],
        conv_texts: List[str],
    ) -> Dict[str, Any]:
        # 1. Deduplicate and validate cited product IDs (capped at MAX_CITED_PRODUCTS = 10)
        valid_cited: List[str] = []
        seen_pids: Set[str] = set()
        for pid in cited_product_ids:
            if pid in self.cat.by_id and pid not in seen_pids:
                valid_cited.append(pid)
                seen_pids.add(pid)
            if len(valid_cited) >= MAX_CITED_PRODUCTS:
                break
        valid_cited_set = set(valid_cited)

        # 2. Validate cited policy sections
        valid_secs: List[str] = []
        seen_secs: Set[str] = set()
        for sec in cited_policy_sections:
            if sec in self.policy.valid_section_ids and sec not in seen_secs:
                valid_secs.append(sec)
                seen_secs.add(sec)

        # 3. Validate stated_prices strictly against catalogue + cited set
        valid_prices: List[Dict[str, Any]] = []
        for sp in stated_prices:
            pid = sp.get("product_id")
            if pid in valid_cited_set and pid in self.cat.by_id:
                actual_price = int(self.cat.by_id[pid]["price_inr"])
                valid_prices.append({"product_id": pid, "price_inr": actual_price})

        # 4. Validate stated_facts strictly (never allow unknown/null or un-cited claims)
        valid_facts: List[Dict[str, Any]] = []
        for sf in stated_facts:
            pid = sf.get("product_id")
            field = sf.get("field")
            if pid not in valid_cited_set or pid not in self.cat.by_id or not field:
                continue
            prod = self.cat.by_id[pid]
            present, true_val = AttributeEngine.get_field(prod, field)
            if not present or true_val is None:
                continue
            valid_facts.append({"product_id": pid, "field": field, "value": true_val})

        # 5. Audit free-text currency mentions against allowed rupee values
        allowed: Set[float] = extract_conversation_numbers(conv_texts)
        if valid_secs:
            allowed |= set(self.policy.policy_amounts)
        for pid in valid_cited:
            prod = self.cat.by_id[pid]
            pr = float(prod["price_inr"])
            mrp = float(prod["mrp_inr"])
            allowed |= {pr, mrp, mrp - pr}

        bad_amounts = [
            a for a in extract_text_amounts(answer_text)
            if not any(abs(a - x) <= PRICE_TOLERANCE for x in allowed)
        ]
        safe_text = answer_text
        if bad_amounts:
            # Strip unverified rupee amounts rather than risking a -3 price hallucination
            safe_text = CURRENCY_RE.sub(
                lambda m: m.group(0)
                if any(
                    abs(_num(m.group(1) or m.group(3), m.group(2) or m.group(4)) - x) <= PRICE_TOLERANCE
                    for x in allowed
                )
                else "[unverified amount removed]",
                safe_text,
            )

        # 6. Ensure answer/clarify always has at least one citation (except explicit product-identity prompt)
        final_action = action
        is_product_identity_clarify = (
            final_action == "clarify"
            and safe_text.strip() == "Which product are you referring to?"
        )
        if final_action in ("answer", "clarify") and not valid_cited and not valid_secs and not is_product_identity_clarify:
            final_action = "refuse"
            safe_text = "I couldn't verify a matching catalogue item or policy section for this request."

        return {
            "action": final_action,
            "answer_text": safe_text.strip(),
            "cited_product_ids": valid_cited,
            "cited_policy_sections": valid_secs,
            "stated_prices": valid_prices,
            "stated_facts": valid_facts,
            "hallucinated_prices_blocked": len(bad_amounts),
        }
