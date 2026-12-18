"""Deterministic Answer / Clarify / Refuse Classifier implementing R3 strict rules."""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Optional, Tuple

from app.retrieval.attribute_engine import KNOWN_ATTRIBUTE_KEYS, AttributeEngine
from app.retrieval.catalogue_investigator import investigate_product_evidence
from app.retrieval.catalogue_loader import CatalogueIndex
from app.retrieval.product_search import ProductSearchEngine
from app.retrieval.query_parser import ParsedQuery
from app.services.policy_service import PolicyService


def rupee(val: int) -> str:
    return f"₹{int(val):,}"


@dataclass
class ActionDecision:
    action: str  # answer | clarify | refuse
    answer_text: str
    cited_product_ids: List[str] = field(default_factory=list)
    cited_policy_sections: List[str] = field(default_factory=list)
    stated_prices: List[Dict[str, Any]] = field(default_factory=list)
    stated_facts: List[Dict[str, Any]] = field(default_factory=list)
    matched_products: List[Dict[str, Any]] = field(default_factory=list)
    clarification_options: List[Dict[str, Any]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    trust_label: str = "Catalogue Verified"
    evidence_status: str = "verified"  # verified | partially_verified | not_verified
    evidence_findings: Optional[Dict[str, Any]] = None
    question_kind: str = "product"  # product | policy | mixed


# Official non-returnable groups (policy 6.1-6.3) expressed as catalogue sub-categories.
NON_RETURNABLE_SUBCATEGORIES: Dict[str, str] = {
    "Face Wash": "6.1",
    "Shampoo": "6.1",
    "Hair Oil": "6.1",
    "Body Lotion": "6.1",
    "Sunscreen": "6.1",
    "Lip Balm": "6.1",
    "Deodorants & Perfumes": "6.1",
    "Wireless Earbuds": "6.2",
    "Wired Earphones": "6.2",
}
RETURN_SECTIONS = {"1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7"}
RETURN_ELIGIBILITY_RE = re.compile(
    r"\b(?:does\s+(?:this|that|it|the)\s+(?:particular\s+)?(?:product|item|shampoo|earphone|headphones?|bottle|kettle|shoes?|jeans)?\s*(?:have|come\s+with)\s+(?:a\s+)?(?:returns?|refunds?)"
    r"|does\s+(?:this|that|it|the)\s+(?:particular\s+)?(?:product|item)?\s*qualify\s+for\s+(?:returns?|refunds?)"
    r"|is\s+(?:this|that|it|the|sku-[a-z0-9]+)\s*(?:particular\s+)?(?:product|item)?\s*(?:returnable|non[- ]?returnable|refundable|eligible\s+for\s+(?:returns?|refunds?))"
    r"|can\s+(?:this|that|it|the)\s+(?:particular\s+)?(?:product|item)?\s*be\s+(?:returned|refunded)"
    r"|(?:return\s+eligibility|refund\s+eligibility|returnable|non[- ]?returnable)\s+(?:of|for)\s+(?:this|that|it|sku-[a-z0-9]+))\b",
    re.I,
)


class ActionClassifier:
    """Decides answer / clarify / refuse strictly in deterministic Python code."""

    def __init__(
        self,
        catalogue: CatalogueIndex,
        search_engine: ProductSearchEngine,
        policy_service: PolicyService,
    ):
        self.cat = catalogue
        self.search = search_engine
        self.policy = policy_service

    def _clarify_response(
        self,
        matches: List[Dict[str, Any]],
        diff_label: str,
        include_prices: bool = True,
        include_stock: bool = True,
    ) -> ActionDecision:
        top = matches[:8]
        cited = [p["product_id"] for p in top]
        options = []
        parts = []
        for p in top:
            pid = p["product_id"]
            st = p["stock_status"].replace("_", " ")
            pr = int(p["price_inr"])
            diff_parts = []
            if include_prices:
                diff_parts.append(rupee(pr))
            if include_stock:
                diff_parts.append(st)
            options.append(
                {
                    "product_id": pid,
                    "title": p["title"],
                    "brand": p["brand"],
                    "price_inr": pr,
                    "stock_status": p["stock_status"],
                    "key_diff": " | ".join(diff_parts),
                }
            )
            parts.append(f"{p['title']} [{pid}] ({rupee(pr)}, {st})")

        more_note = f" (showing {len(top)} of {len(matches)})" if len(matches) > len(top) else ""
        text = (
            f"I found {len(matches)} matching products in the catalogue that differ in {diff_label}{more_note}: "
            + "; ".join(parts)
            + ". Which one do you mean?"
        )
        return ActionDecision(
            action="clarify",
            answer_text=text,
            cited_product_ids=cited,
            matched_products=top,
            clarification_options=options,
            notes=[f"Clarification triggered: {len(matches)} products match and differ in {diff_label}."],
            trust_label="Needs Clarification",
        )

    def _decide_compare(self, parsed: ParsedQuery, matches_from_pool: List[Dict[str, Any]]) -> ActionDecision:
        from app.retrieval.query_parser import QueryParser

        parser = QueryParser(self.cat)
        compared_products: List[Dict[str, Any]] = []

        failed_segments: List[Tuple[str, ParsedQuery]] = []
        if parsed.explicit_sku_ids:
            for pid in parsed.explicit_sku_ids:
                if pid in self.cat.by_id:
                    compared_products.append(self.cat.by_id[pid])
            if len(compared_products) == 1:
                anchor = compared_products[0]
                peer_pool = [
                    p
                    for p in self.cat.products
                    if p["product_id"] != anchor["product_id"]
                    and (
                        p["sub_category"] == anchor["sub_category"]
                        or (parsed.sub_categories and p["sub_category"] in parsed.sub_categories)
                    )
                    and (not parsed.require_in_stock or p["stock_status"] != "out_of_stock")
                ]
                peer_pool.sort(key=lambda p: (0 if p.get("_product_line") != anchor.get("_product_line") else 1, abs(int(p["price_inr"]) - int(anchor["price_inr"])), p["product_id"]))
                if peer_pool:
                    compared_products.append(peer_pool[0])
        elif len(parsed.compare_segments) >= 2:
            # Resolve each segment independently; carry over brand/sub_category context if omitted in 2nd segment
            seg_contexts: List[ParsedQuery] = [parser.parse(seg) for seg in parsed.compare_segments]
            shared_brand = next((s.brand for s in seg_contexts if s.brand), parsed.brand)
            shared_subs = next((s.sub_categories for s in seg_contexts if s.sub_categories), parsed.sub_categories)
            shared_line = next((s.product_line for s in seg_contexts if s.product_line), parsed.product_line)

            for seg_text, sc in zip(parsed.compare_segments, seg_contexts):
                same_sub_ctx = not sc.sub_categories or sc.sub_categories == shared_subs
                if not sc.brand and shared_brand and not sc.product_line and same_sub_ctx:
                    sc.brand = shared_brand
                if not sc.sub_categories and shared_subs and not sc.brand and not sc.product_line:
                    sc.sub_categories = list(shared_subs)
                if not sc.product_line and shared_line and (sc.colour or sc.material or sc.numeric_filters) and same_sub_ctx:
                    sc.product_line = shared_line
                seg_hits, _ = self.search.search_and_rank(sc)
                if seg_hits:
                    for h in seg_hits:
                        if h["product_id"] not in {x["product_id"] for x in compared_products}:
                            compared_products.append(h)
                            break
                else:
                    failed_segments.append((seg_text, sc))
        elif len(matches_from_pool) >= 2:
            # Prefer two products with distinct product lines or prices when user asks "compare two available kettles"
            picked: List[Dict[str, Any]] = []
            seen_lines = set()
            for m in matches_from_pool:
                line = m.get("_product_line", m["title"])
                if line not in seen_lines:
                    picked.append(m)
                    seen_lines.add(line)
                if len(picked) == 2:
                    break
            compared_products = picked if len(picked) >= 2 else matches_from_pool[:2]

        if len(compared_products) < 2:
            variant_notes: List[str] = []
            suggestion_products: List[Dict[str, Any]] = list(compared_products)
            for seg_text, sc in failed_segments:
                if sc.numeric_filters or sc.colour or sc.material or sc.string_filters:
                    from dataclasses import replace

                    relaxed = replace(
                        sc,
                        numeric_filters={},
                        string_filters={},
                        colour=None,
                        material=None,
                    )
                    base_hits, _ = self.search.search_and_rank(relaxed)
                    if base_hits:
                        unit_suffix = {
                            "thickness_mm": " mm",
                            "sweep_mm": " mm",
                            "tip_mm": " mm",
                            "capacity_l": " L",
                            "volume_or_cap_ml": " ml",
                            "capacity_mah": " mAh",
                            "watt_any": " W",
                            "weight_kg": " kg",
                            "weight_g": " g",
                            "size_cm": " cm",
                            "length_ft": " ft",
                            "length_any": " m",
                        }
                        avail_vals: List[str] = []
                        attr_samples: List[Dict[str, Any]] = []
                        seen_vals = set()
                        for key in sc.numeric_filters.keys():
                            suf = unit_suffix.get(key, "")
                            for bh in base_hits:
                                attrs = bh.get("attributes") or {}
                                val = (
                                    attrs.get("volume_ml", attrs.get("capacity_ml"))
                                    if key == "volume_or_cap_ml"
                                    else attrs.get("wattage_w", attrs.get("output_w"))
                                    if key == "watt_any"
                                    else attrs.get("length_m", attrs.get("cable_length_m"))
                                    if key == "length_any"
                                    else attrs.get(key)
                                )
                                if val is not None:
                                    label = f"{val}{suf}"
                                    if label not in seen_vals:
                                        seen_vals.add(label)
                                        avail_vals.append(label)
                                        attr_samples.append(bh)
                        if not avail_vals and sc.colour:
                            for bh in base_hits:
                                col = (bh.get("attributes") or {}).get("colour")
                                if col and str(col).lower() not in seen_vals:
                                    seen_vals.add(str(col).lower())
                                    avail_vals.append(str(col))
                                    attr_samples.append(bh)
                        if not avail_vals and sc.material:
                            for bh in base_hits:
                                mat = (bh.get("attributes") or {}).get("material")
                                if mat and str(mat).lower() not in seen_vals:
                                    seen_vals.add(str(mat).lower())
                                    avail_vals.append(str(mat))
                                    attr_samples.append(bh)
                        for s_prod in (attr_samples or base_hits)[:3]:
                            if s_prod["product_id"] not in {x["product_id"] for x in suggestion_products}:
                                suggestion_products.append(s_prod)
                        sub_lbl = ", ".join(sc.sub_categories) if sc.sub_categories else "matching catalogue products"
                        if avail_vals:
                            variant_notes.append(
                                f'"{seg_text}" is not available in our verified catalogue (available {sub_lbl} variants: {", ".join(avail_vals[:8])}).'
                            )
                        else:
                            variant_notes.append(f'No verified {sub_lbl} variant matched "{seg_text}".')
            if variant_notes:
                return ActionDecision(
                    action="refuse",
                    answer_text=" ".join(variant_notes) + " Please choose two available verified variants to compare.",
                    cited_product_ids=[p["product_id"] for p in suggestion_products[:5]],
                    matched_products=suggestion_products[:5],
                    notes=["Requested comparison variant unavailable; surfaced verified catalogue variants."],
                    trust_label="Information Unavailable",
                )
            return ActionDecision(
                action="refuse",
                answer_text="I couldn't find two verified catalogue products matching your comparison request.",
                notes=["Comparison failed: fewer than 2 matching products found."],
                trust_label="Information Unavailable",
            )

        compared_products = compared_products[:5]
        cited = [p["product_id"] for p in compared_products]
        prices = [{"product_id": p["product_id"], "price_inr": int(p["price_inr"])} for p in compared_products]
        min_p = min(int(p["price_inr"]) for p in compared_products)
        cheapest = [p for p in compared_products if int(p["price_inr"]) == min_p]

        desc_parts = [f"{p['title']} [{p['product_id']}] is {rupee(p['price_inr'])} ({p['stock_status'].replace('_', ' ')})" for p in compared_products]
        cheapest_str = ", ".join(f"{p['title']} [{p['product_id']}]" for p in cheapest)
        text = "; ".join(desc_parts) + f". Cheapest option: {cheapest_str} at {rupee(min_p)}."

        return ActionDecision(
            action="answer",
            answer_text=text,
            cited_product_ids=cited,
            stated_prices=prices,
            matched_products=compared_products,
            notes=["Deterministic comparison across verified catalogue products."],
            trust_label="Catalogue Verified",
        )

    def _non_returnable_section(self, prod: Dict[str, Any]) -> Optional[str]:
        sec = NON_RETURNABLE_SUBCATEGORIES.get(prod["sub_category"])
        if sec:
            return sec
        if prod["sub_category"] == "Trimmers" and "trimmer" in prod["title"].lower():
            return "6.3"
        return None

    @staticmethod
    def _extract_product_return_flags(prod: Dict[str, Any]) -> Tuple[Optional[bool], Optional[bool], Optional[int]]:
        """Read explicit catalogue-level returnability fields without inventing missing values."""
        attrs = prod.get("attributes") or {}
        pos_val: Optional[bool] = None
        for src in (prod, attrs):
            for key in ("returnable", "return_eligible", "is_returnable"):
                if isinstance(src.get(key), bool):
                    val = bool(src[key])
                    if pos_val is not None and pos_val != val:
                        return True, False, None  # signal internal conflict
                    pos_val = val
        non_ret: Optional[bool] = None
        for src in (prod, attrs):
            if isinstance(src.get("non_returnable"), bool):
                non_ret = bool(src["non_returnable"])
        ret_days: Optional[int] = None
        for src in (prod, attrs):
            raw_d = src.get("return_window_days", src.get("return_days"))
            if isinstance(raw_d, (int, float)) and not isinstance(raw_d, bool):
                ret_days = int(raw_d)
        return pos_val, non_ret, ret_days

    def _evaluate_product_return_eligibility(
        self,
        prod: Dict[str, Any],
        raw_query: str,
        rule_secs: List[str],
    ) -> ActionDecision:
        """Strictly distinguish catalogue-confirmed eligibility, policy exclusions, conflicts, and unknown gaps."""
        pid = prod["product_id"]
        price = int(prod["price_inr"])
        valid = self.policy.policy_index.valid_section_ids
        s6 = self._non_returnable_section(prod)
        pos_val, non_ret, ret_days = self._extract_product_return_flags(prod)

        # Normalize explicit boolean markers from catalogue
        explicit_returnable: Optional[bool] = pos_val
        conflict = False
        if pos_val is not None and non_ret is not None and pos_val == non_ret:
            conflict = True
        elif explicit_returnable is None and non_ret is not None:
            explicit_returnable = not non_ret
        if explicit_returnable is False and ret_days is not None and ret_days > 0:
            conflict = True
        if explicit_returnable is True and s6 is not None:
            # Catalogue claims unconditionally returnable while store policy Section 6 restricts it
            conflict = True

        # Check conflict between warranty_months == 0 and description claiming warranty, if warranty involved
        if conflict:
            secs = [s for s in ([s6] if s6 else []) + ["1.1"] if s in valid]
            return ActionDecision(
                action="refuse",
                answer_text=(
                    f"{prod['title']} [{pid}]: Sorry, I found conflicting return information between the "
                    "product listing and our store policy, so I couldn't confirm its return eligibility. "
                    "Please contact our customer support team for clarification."
                ),
                cited_product_ids=[pid],
                cited_policy_sections=list(dict.fromkeys(secs)),
                matched_products=[prod],
                notes=["Conflicting catalogue and store policy returnability detected; refused safely."],
                trust_label="Information Unavailable",
                evidence_status="not_verified",
                question_kind="mixed",
            )

        # CASE B: Explicitly marked non-returnable in catalogue
        if explicit_returnable is False:
            secs = [s for s in ([s6] if s6 else ["1.1"]) if s in valid]
            asking_non_ret = bool(re.search(r"\bnon[- ]?returnable\b", raw_query, re.I))
            msg = (
                f"{prod['title']} [{pid}]: Yes, this product is listed as non-returnable under our store policy."
                if asking_non_ret
                else f"{prod['title']} [{pid}]: Sorry, this product is not eligible for returns under our store policy."
            )
            return ActionDecision(
                action="answer",
                answer_text=msg,
                cited_product_ids=[pid],
                cited_policy_sections=secs,
                stated_prices=[{"product_id": pid, "price_inr": price}],
                stated_facts=[{"product_id": pid, "field": "stock_status", "value": prod["stock_status"]}],
                matched_products=[prod],
                notes=["Explicitly marked non-returnable in catalogue."],
                trust_label="Catalogue Verified",
                question_kind="mixed",
            )

        # Scenario 5 & 7: Category explicitly governed by Section 6 non-returnable rules (6.1/6.2/6.3)
        if s6 and s6 in valid:
            secs = [s6]
            if re.search(r"\b(?:damaged|defective|wrong)\b", raw_query, re.I) and "1.7" in valid:
                secs.append("1.7")
            if s6 == "6.3":
                detail = "Beard trimmers cannot be returned once used, unless damaged, defective, or wrong (Section 1.7)."
            elif s6 == "6.2":
                detail = "In-ear earphones and earbuds cannot be returned once the hygiene seal is broken, unless damaged, defective, or wrong (Section 1.7)."
            else:
                detail = "Beauty and personal care items cannot be returned once the seal is opened; unopened sealed items follow the 30-day return rules, and damaged, defective, or wrong items are covered by Section 1.7."
            return ActionDecision(
                action="answer",
                answer_text=f"{prod['title']} [{pid}]: {detail}",
                cited_product_ids=[pid],
                cited_policy_sections=secs,
                stated_prices=[{"product_id": pid, "price_inr": price}],
                stated_facts=[{"product_id": pid, "field": "stock_status", "value": prod["stock_status"]}],
                matched_products=[prod],
                notes=[f"Governed by non-returnable category policy Section {s6}."],
                trust_label="Catalogue Verified",
                question_kind="mixed",
            )

        # CASE A: Explicitly confirmed return-eligible in catalogue
        if explicit_returnable is True:
            window_days = ret_days if ret_days is not None and ret_days > 0 else 30
            secs = [s for s in dict.fromkeys(["1.1", *[x for x in rule_secs if x in RETURN_SECTIONS]]) if s in valid]
            return ActionDecision(
                action="answer",
                answer_text=(
                    f"{prod['title']} [{pid}]: This product is eligible for returns within {window_days} days "
                    "of delivery when unused, unwashed, and in original packaging with all tags."
                ),
                cited_product_ids=[pid],
                cited_policy_sections=secs,
                stated_prices=[{"product_id": pid, "price_inr": price}],
                stated_facts=[{"product_id": pid, "field": "stock_status", "value": prod["stock_status"]}],
                matched_products=[prod],
                notes=["Explicitly return-eligible in catalogue + Policy 1.1."],
                trust_label="Catalogue Verified",
                question_kind="mixed",
            )

        # CASE C / D: General 30-day store policy exists (1.1), but product-specific return eligibility is missing from catalogue
        if "1.1" in valid:
            return ActionDecision(
                action="refuse",
                answer_text=(
                    f"{prod['title']} [{pid}]: Our store has a 30-day return policy for eligible products, "
                    "but I couldn't confirm whether this particular product qualifies. "
                    "Please contact our customer support team for clarification."
                ),
                cited_product_ids=[pid],
                cited_policy_sections=["1.1"],
                matched_products=[prod],
                notes=["Product-specific return eligibility absent from catalogue; distinguished from general Section 1.1 policy."],
                trust_label="Information Unavailable",
                evidence_status="partially_verified",
                question_kind="mixed",
            )

        return ActionDecision(
            action="refuse",
            answer_text=(
                f"{prod['title']} [{pid}]: Sorry, I couldn't confirm whether this product is eligible for returns. "
                "Please contact our customer support team for clarification."
            ),
            cited_product_ids=[pid],
            matched_products=[prod],
            notes=["Neither catalogue nor policy confirms return eligibility."],
            trust_label="Information Unavailable",
            evidence_status="not_verified",
            question_kind="mixed",
        )

    def _decide_mixed(
        self,
        parsed: ParsedQuery,
        raw_query: str,
        matches: List[Dict[str, Any]],
        rule_sections: List[str],
    ) -> ActionDecision:
        """Product question + policy question: catalogue evidence and official policy evidence together."""
        single = len(matches) == 1
        prod = matches[0]
        pid = prod["product_id"]
        price = int(prod["price_inr"])
        valid = self.policy.policy_index.valid_section_ids

        if RETURN_ELIGIBILITY_RE.search(raw_query) and single:
            return self._evaluate_product_return_eligibility(prod, raw_query, rule_sections)

        sec_ids: List[str] = [s for s in rule_sections if s in valid]
        product_lines: List[str] = []   # "About the product" notes (catalogue facts only)
        policy_notes: List[str] = []    # product-specific application of an official clause
        cite_only: List[str] = []       # cited but not expanded as a block

        # Product-specific application of the official rules
        if single:
            if any(s in RETURN_SECTIONS for s in sec_ids):
                s6 = self._non_returnable_section(prod)
                if s6 and s6 in valid and s6 not in sec_ids:
                    sec_ids.insert(0, s6)
            if "1.6" in sec_ids and prod["category"] not in ("Apparel", "Footwear"):
                policy_notes.append(
                    "The policy lists exchanges only for apparel and footwear; it does not specify exchanges for this product (Policy 1.6)."
                )
            if "4.2" in sec_ids:
                if price > 10000:
                    policy_notes.append("This item alone is above the ₹10,000 COD limit, which applies to the total order value (Policy 4.2).")
                else:
                    policy_notes.append("This item alone is within the ₹10,000 COD limit, which applies to the total order value (Policy 4.2).")
            if "2.1" in sec_ids:
                if price >= 499:
                    policy_notes.append("This item alone meets the ₹499 free-delivery threshold (Policy 2.1).")
                else:
                    policy_notes.append("This item alone is below ₹499, so delivery is charged ₹49 unless the order total reaches ₹499 (Policy 2.1).")
            if prod["stock_status"] == "out_of_stock" and set(sec_ids) & {"2.1", "2.2", "4.2"} and "2.5" in valid:
                if "2.5" not in sec_ids:
                    sec_ids.append("2.5")
            if set(sec_ids) & {"3.2", "3.3", "3.4"} and "3.1" in valid:
                present, months = AttributeEngine.get_field(prod, "warranty_months")
                cite_only.append("3.1")
                if present:
                    policy_notes.append(f"This product lists a {months}-month brand warranty (Policy 3.1).")
                else:
                    policy_notes.append(
                        "No warranty period is listed for this product, so it has no brand warranty (Policy 3.1); "
                        "it is still covered by the 30-day return policy (Section 1)."
                    )
            if parsed.requested_attribute and parsed.requested_attribute[1] != "warranty":
                keys, mode = parsed.requested_attribute
                chk = AttributeEngine.check_product_attribute(prod, keys, mode, raw_query)
                product_lines.append(chk.explanation)

        display_ids = [s for s in sec_ids if s not in cite_only]
        cited_sections = list(dict.fromkeys(sec_ids + cite_only))

        sections_out = [
            self.policy._section_out(self.policy.policy_index.by_id[s], raw_query)
            for s in display_ids
            if s in self.policy.policy_index.by_id
        ]
        policy_text = self.policy.compose_answer(sections_out)

        cited_prods = matches[:1] if single else matches[:3]
        if single:
            head = f"{prod['title']} [{pid}] — {rupee(price)}, {prod['stock_status'].replace('_', ' ')}."
        else:
            listing = "; ".join(f"{m['title']} [{m['product_id']}] {rupee(m['price_inr'])}" for m in cited_prods)
            head = (
                f"{len(matches)} variants match your product (e.g. {listing}). "
                "The policy below applies to this product line."
            )

        parts = [head]
        if product_lines:
            parts.append("\n".join(f"• {ln}" for ln in product_lines))
        parts.append(policy_text)
        if policy_notes:
            parts.append("For this product:\n" + "\n".join(f"• {n}" for n in policy_notes))

        facts = [{"product_id": p["product_id"], "field": "stock_status", "value": p["stock_status"]} for p in cited_prods]
        if single:
            present, months = AttributeEngine.get_field(prod, "warranty_months")
            if present and "3.1" in cited_sections:
                facts.append({"product_id": pid, "field": "warranty_months", "value": months})

        return ActionDecision(
            action="answer",
            answer_text="\n\n".join(parts),
            cited_product_ids=[p["product_id"] for p in cited_prods],
            cited_policy_sections=cited_sections,
            stated_prices=[{"product_id": p["product_id"], "price_inr": int(p["price_inr"])} for p in cited_prods],
            stated_facts=facts,
            matched_products=cited_prods,
            notes=[
                f"Mixed question: catalogue evidence for {len(cited_prods)} product(s) + official policy section(s) {', '.join(cited_sections)}."
            ],
            trust_label="Catalogue Verified",
            question_kind="mixed",
        )

    def decide(
        self,
        parsed: ParsedQuery,
        raw_query: str,
        candidate_pool_ids: Optional[List[str]] = None,
    ) -> ActionDecision:
        # 1. Policy / mixed routing FIRST
        has_specific_product = bool(parsed.product_line or parsed.explicit_sku_ids)
        has_product_query_intent = bool(
            parsed.product_line
            or parsed.explicit_sku_ids
            or parsed.brand
            or parsed.asking_price
            or parsed.asking_stock
            or parsed.budget_max is not None
            or parsed.material
            or parsed.colour
            or parsed.numeric_filters
        ) and bool(
            parsed.sub_categories
            or parsed.categories
            or parsed.product_line
            or parsed.explicit_sku_ids
            or parsed.brand
        )

        # 1a-pre. Product-specific return eligibility ("Does this product have a return?", "Is SKU-... returnable?")
        if RETURN_ELIGIBILITY_RE.search(raw_query) and parsed.intent != "compare":
            if has_product_query_intent or candidate_pool_ids:
                matches, _ = self.search.search_and_rank(parsed, candidate_pool_ids=candidate_pool_ids)
                if len(matches) == 1:
                    return self._evaluate_product_return_eligibility(matches[0], raw_query, ["1.1"])
                if len(matches) >= 2:
                    return self._clarify_response(matches, "return eligibility")
            return ActionDecision(
                action="clarify",
                answer_text="Which product are you referring to?",
                notes=["Ambiguous product reference for return eligibility question."],
                trust_label="Needs Clarification",
                evidence_status="partially_verified",
                question_kind="mixed",
            )

        # 1a. MIXED: catalogue product query AND an explicit policy topic in the same question
        if has_product_query_intent and parsed.intent != "compare" and not self.policy.is_policy_gap(raw_query):
            rule_secs = self.policy.match_sections(raw_query, allow_fallback=False)
            if rule_secs:
                matches, _ = self.search.search_and_rank(parsed, candidate_pool_ids=candidate_pool_ids)
                if matches:
                    return self._decide_mixed(parsed, raw_query, matches, rule_secs)

        # 1b. Pure policy question (or honest policy gap)
        if self.policy.is_policy_question(raw_query, has_specific_product_brand=bool(parsed.brand or has_specific_product)):
            pol = self.policy.answer_policy(raw_query)
            if pol.action == "refuse":
                return ActionDecision(
                    action="refuse",
                    answer_text=pol.answer_text,
                    notes=[pol.evidence_note],
                    trust_label="Information Unavailable",
                    question_kind="policy",
                )
            return ActionDecision(
                action="answer",
                answer_text=pol.answer_text,
                cited_policy_sections=pol.cited_policy_sections,
                notes=[pol.evidence_note],
                trust_label="Policy Verified",
                question_kind="policy",
            )

        # 2. Verified Out-Of-Catalogue refusal (only after checking all 5,000 catalogue products)
        if parsed.intent == "out_of_catalogue":
            msg = parsed.out_of_catalogue_reason or (
                f"I checked all {len(self.cat.products):,} products in the Saffron Retail catalogue and found no verified listings matching your request."
            )
            return ActionDecision(
                action="refuse",
                answer_text=msg,
                notes=[parsed.out_of_catalogue_reason or "Verified absent across full catalogue."],
                trust_label="Information Unavailable",
            )

        # 3. Compare intent
        if parsed.intent == "compare":
            if "available" in parsed.normalized_text and not parsed.require_in_stock:
                parsed.require_in_stock = True
            hits, _ = self.search.search_and_rank(parsed, candidate_pool_ids=candidate_pool_ids)
            return self._decide_compare(parsed, hits)

        # 4. Retrieve matching products
        matches, match_quality = self.search.search_and_rank(parsed, candidate_pool_ids=candidate_pool_ids)
        if not matches:
            return ActionDecision(
                action="refuse",
                answer_text="Sorry, this product is not available in our catalogue.",
                notes=["No catalogue product matched the extracted constraints."],
                trust_label="Information Unavailable",
            )

        # 5. Superlative (cheapest / costliest / longest battery / highest rated)
        if parsed.intent == "superlative" or parsed.sort_by in ("price_asc", "price_desc"):
            pool = matches
            if parsed.sort_by == "battery_desc":
                bat_candidates: List[Tuple[float, str, Dict[str, Any]]] = []
                for p in pool:
                    ok_h, val_h = AttributeEngine.get_field(p, "battery_life_hours")
                    if ok_h and val_h is not None:
                        bat_candidates.append((float(val_h), "hours", p))
                        continue
                    ok_m, val_m = AttributeEngine.get_field(p, "runtime_min")
                    if ok_m and val_m is not None:
                        bat_candidates.append((float(val_m) / 60.0, "min", p))
                if not bat_candidates:
                    return ActionDecision(
                        action="refuse",
                        answer_text="I couldn't verify battery life for any of these matching products in the available catalogue, so I cannot tell which lasts longest.",
                        cited_product_ids=[p["product_id"] for p in pool[:5]],
                        matched_products=[] if parsed.is_pool_selector else pool[:5],
                        notes=["Battery life missing across all candidate products."],
                        trust_label="Information Unavailable",
                    )
                max_h = max(h for h, _, _ in bat_candidates)
                winners = [p for h, _, p in bat_candidates if abs(h - max_h) < 1e-6]
                chosen = min(winners, key=lambda p: (int(p["price_inr"]), p["product_id"]))
                pid = chosen["product_id"]
                ok_raw, raw_val = AttributeEngine.get_field(chosen, "battery_life_hours")
                bat_desc = f"{raw_val} hours" if ok_raw else f"{AttributeEngine.get_field(chosen, 'runtime_min')[1]} minutes"
                pr = int(chosen["price_inr"])
                missing_cnt = len(pool) - len(bat_candidates)
                extra = f" ({missing_cnt} other item(s) had unavailable battery specs.)" if missing_cnt > 0 else ""
                return ActionDecision(
                    action="answer",
                    answer_text=(
                        f"The longest verified battery life among {len(bat_candidates)} product(s) with battery data is "
                        f"{chosen['title']} [{pid}] at {bat_desc} (Price {rupee(pr)}, {chosen['stock_status'].replace('_', ' ')}).{extra}"
                    ),
                    cited_product_ids=[pid],
                    stated_prices=[{"product_id": pid, "price_inr": pr}],
                    stated_facts=[
                        {
                            "product_id": pid,
                            "field": "battery_life_hours" if ok_raw else "runtime_min",
                            "value": raw_val if ok_raw else AttributeEngine.get_field(chosen, "runtime_min")[1],
                        }
                    ],
                    matched_products=[chosen],
                    notes=[f"Deterministic longest-battery selection across {len(bat_candidates)} verified items."],
                    trust_label="Catalogue Verified",
                )
            elif parsed.sort_by == "rating_desc":
                rated_pool = [p for p in pool if p.get("rating") is not None]
                if not rated_pool:
                    return ActionDecision(
                        action="refuse",
                        answer_text="Customer ratings are not specified in the catalogue for these matching products.",
                        matched_products=[] if parsed.is_pool_selector else pool[:5],
                        notes=["Customer ratings unavailable across candidate products."],
                        trust_label="Information Unavailable",
                    )
                top_r = max(float(p["rating"]) for p in rated_pool)
                chosen = max([p for p in rated_pool if float(p["rating"]) == top_r], key=lambda p: (int(p.get("review_count", 0)), -int(p["price_inr"])))
                pid = chosen["product_id"]
                pr = int(chosen["price_inr"])
                return ActionDecision(
                    action="answer",
                    answer_text=(
                        f"Highest verified customer rating is {chosen['title']} [{pid}] at "
                        f"{top_r:.1f}/5 ({chosen.get('review_count', 0)} reviews, Price {rupee(pr)})."
                    ),
                    cited_product_ids=[pid],
                    stated_prices=[{"product_id": pid, "price_inr": pr}],
                    stated_facts=[{"product_id": pid, "field": "rating", "value": top_r}],
                    matched_products=[chosen],
                    notes=[f"Deterministic highest-rating selection across {len(rated_pool)} rated items."],
                    trust_label="Catalogue Verified",
                )
            elif parsed.sort_by == "price_desc":
                target_price = max(int(p["price_inr"]) for p in pool)
                chosen = max(pool, key=lambda p: (int(p["price_inr"]), p["product_id"]))
                adj = "most expensive"
            else:
                target_price = min(int(p["price_inr"]) for p in pool)
                chosen = min(pool, key=lambda p: (int(p["price_inr"]), p["product_id"]))
                adj = "cheapest"
            pid = chosen["product_id"]
            st_text = chosen["stock_status"].replace("_", " ")
            return ActionDecision(
                action="answer",
                answer_text=(
                    f"The {adj} of {len(pool)} matching product(s) is {chosen['title']} [{pid}] "
                    f"at {rupee(target_price)} ({st_text})."
                ),
                cited_product_ids=[pid],
                stated_prices=[{"product_id": pid, "price_inr": target_price}],
                stated_facts=[{"product_id": pid, "field": "stock_status", "value": chosen["stock_status"]}],
                matched_products=[chosen],
                notes=[f"Deterministic {adj} selection across {len(pool)} verified candidates."],
                trust_label="Catalogue Verified",
            )

        # 5b. Non-equivalence guard for nuanced browse queries (e.g. "waterproof shoes", "faded jeans")
        if (parsed.requires_waterproof or parsed.nuanced_feature_terms) and not (
            parsed.explicit_sku_ids or parsed.product_line
        ):
            verified_hits = []
            partial_water_resistant = []
            for p in matches:
                inv = investigate_product_evidence(p, raw_query)
                if inv["evidence_status"] == "verified":
                    verified_hits.append(p)
                elif parsed.requires_waterproof and inv["evidence_status"] == "partially_verified":
                    partial_water_resistant.append(p)
            if not verified_hits:
                scope_label = (
                    ", ".join(parsed.sub_categories[:3])
                    if parsed.sub_categories
                    else (", ".join(parsed.categories) if parsed.categories else "matching")
                )
                if parsed.requires_waterproof:
                    partial_note = (
                        f" ({len(partial_water_resistant)} item(s) list water-resistance / splash protection, which is not verified as full waterproofing.)"
                        if partial_water_resistant
                        else ""
                    )
                    return ActionDecision(
                        action="refuse",
                        answer_text=f"I checked all {len(matches)} {scope_label} products in the catalogue — none confirm full waterproofing.{partial_note}",
                        notes=["Waterproof requested; water-resistant/absent specs are not equated to waterproof."],
                        trust_label="Information Unavailable",
                        evidence_status="partially_verified" if partial_water_resistant else "not_verified",
                    )
                term_str = ", ".join(parsed.nuanced_feature_terms)
                return ActionDecision(
                    action="refuse",
                    answer_text=f"I checked all {len(matches)} {scope_label} products in the catalogue — none confirm '{term_str}' in their attributes or description.",
                    notes=[f"Nuanced feature '{term_str}' not verified in matching catalogue entries."],
                    trust_label="Information Unavailable",
                    evidence_status="not_verified",
                )
            matches = verified_hits

        # 6. Browse / Filter request -> Answer listing up to 8 verified options
        if parsed.intent == "filter_browse" or (
            parsed.brand and not parsed.product_line and not parsed.asking_price and not parsed.asking_stock and not parsed.requested_attribute
        ) or ((parsed.requires_waterproof or parsed.nuanced_feature_terms) and not (parsed.explicit_sku_ids or parsed.product_line)):

            top = matches[:8]
            cited = [p["product_id"] for p in top]
            prices = [{"product_id": p["product_id"], "price_inr": int(p["price_inr"])} for p in top]
            facts: List[Dict[str, Any]] = []
            if "battery_life" in parsed.discovery_attributes:
                for p in top[:5]:
                    bat = (p.get("attributes") or {}).get("battery_life_hours")
                    if bat is not None:
                        facts.append({"product_id": p["product_id"], "field": "battery_life_hours", "value": bat})
            if "bluetooth" in parsed.discovery_attributes:
                for p in top[:5]:
                    attrs = p.get("attributes") or {}
                    if "connectivity" in attrs:
                        facts.append({"product_id": p["product_id"], "field": "connectivity", "value": attrs["connectivity"]})
                    elif "bluetooth_version" in attrs:
                        facts.append({"product_id": p["product_id"], "field": "bluetooth_version", "value": attrs["bluetooth_version"]})

            opts_text = "; ".join(
                f"{p['title']} [{p['product_id']}] ({rupee(p['price_inr'])}, {p['stock_status'].replace('_', ' ')})"
                for p in top[:5]
            )
            return ActionDecision(
                action="answer",
                answer_text=f"Found {len(matches)} verified matching product(s): {opts_text}.",
                cited_product_ids=cited,
                stated_prices=prices,
                stated_facts=facts,
                matched_products=top,
                notes=[f"Filtered catalogue search returned {len(matches)} exact matches."],
                trust_label="Catalogue Verified",
            )

        # 7. Attribute Question (specific attribute asked on matched product(s))
        if parsed.intent == "attribute":
            if parsed.unanswerable_topic:
                top_prod = matches[0] if len(matches) == 1 else None
                cited = [top_prod["product_id"]] if top_prod else []
                label = parsed.unanswerable_topic.replace("_", " ")
                msg = (
                    f"The catalogue entry for {top_prod['title']} [{top_prod['product_id']}] does not specify {label}, so I cannot verify it."
                    if top_prod
                    else f"The catalogue does not store {label} for products, so I cannot confirm it."
                )
                return ActionDecision(
                    action="refuse",
                    answer_text=msg,
                    cited_product_ids=cited,
                    matched_products=[top_prod] if top_prod else [],
                    notes=[f"Unanswerable topic '{parsed.unanswerable_topic}' is absent from catalogue schema."],
                    trust_label="Information Unavailable",
                )

            if parsed.requested_attribute:
                keys, mode = parsed.requested_attribute
                if mode == "discount":
                    # Handle discount question ("kitna discount hai")
                    if len(matches) >= 2 and len({(int(p["price_inr"]), int(p["mrp_inr"])) for p in matches}) > 1:
                        return self._clarify_response(matches, "price and discount")
                    prod = matches[0]
                    pid = prod["product_id"]
                    pr, mrp, disc = int(prod["price_inr"]), int(prod["mrp_inr"]), int(prod["discount_inr"])
                    return ActionDecision(
                        action="answer",
                        answer_text=f"{prod['title']} [{pid}] has a discount of {rupee(disc)} (MRP {rupee(mrp)}, selling price {rupee(pr)}).",
                        cited_product_ids=[pid],
                        stated_prices=[{"product_id": pid, "price_inr": pr}],
                        stated_facts=[
                            {"product_id": pid, "field": "mrp_inr", "value": mrp},
                            {"product_id": pid, "field": "discount_inr", "value": disc},
                        ],
                        matched_products=[prod],
                        notes=["Exact MRP and selling price verified from catalogue."],
                        trust_label="Catalogue Verified",
                    )

                checks = [
                    AttributeEngine.check_product_attribute(
                        p,
                        keys,
                        mode,
                        raw_query,
                        applicable_keys=self.cat.subcat_attribute_keys.get(p["sub_category"]),
                    )
                    for p in matches
                ]
                if len(matches) == 1:
                    prod = matches[0]
                    pid = prod["product_id"]
                    app_keys = self.cat.subcat_attribute_keys.get(prod["sub_category"])
                    multi_reqs = AttributeEngine.detect_requested_attributes(raw_query)

                    if len(multi_reqs) >= 2:
                        m_checks = [
                            AttributeEngine.check_product_attribute(prod, mk, mm, raw_query, applicable_keys=app_keys)
                            for mk, mm in multi_reqs
                        ]
                        present_checks = [mc for mc in m_checks if mc.present]
                        missing_checks = [mc for mc in m_checks if not mc.present]
                        facts = [
                            {"product_id": pid, "field": mc.key, "value": mc.value}
                            for mc in present_checks
                            if mc.value is not None
                        ]
                        pols = list(dict.fromkeys(mc.policy_citation for mc in m_checks if mc.policy_citation))
                        pr = int(prod["price_inr"])
                        summary_bits = [mc.explanation.rstrip(".") for mc in m_checks]
                        if not present_checks:
                            return ActionDecision(
                                action="refuse",
                                answer_text=f"{prod['title']} [{pid}]: " + "; ".join(summary_bits) + ".",
                                cited_product_ids=[pid],
                                matched_products=[prod],
                                notes=["None of the requested attributes were specified in the catalogue entry."],
                                trust_label="Information Unavailable",
                                evidence_status="not_verified",
                            )
                        ev_st = "partially_verified" if missing_checks else "verified"
                        return ActionDecision(
                            action="answer",
                            answer_text=f"{prod['title']} [{pid}]: " + " | ".join(summary_bits) + f". (Price {rupee(pr)}, {prod['stock_status'].replace('_', ' ')}).",
                            cited_product_ids=[pid],
                            cited_policy_sections=pols,
                            stated_prices=[{"product_id": pid, "price_inr": pr}],
                            stated_facts=facts,
                            matched_products=[prod],
                            notes=[f"Evaluated {len(m_checks)} requested attributes deterministically."],
                            trust_label="Catalogue Verified",
                            evidence_status=ev_st,
                        )

                    chk = checks[0]
                    inv = investigate_product_evidence(
                        prod,
                        raw_query,
                        requested_keys=keys,
                        primary_check=chk,
                    )
                    if not chk.present:
                        if inv["evidence_status"] == "verified":
                            pr = int(prod["price_inr"])
                            return ActionDecision(
                                action="answer",
                                answer_text=f"{prod['title']} [{pid}]: {inv['summary']} (Price {rupee(pr)}, {prod['stock_status'].replace('_', ' ')}).",
                                cited_product_ids=[pid],
                                stated_prices=[{"product_id": pid, "price_inr": pr}],
                                stated_facts=[{"product_id": pid, "field": "stock_status", "value": prod["stock_status"]}],
                                matched_products=[prod],
                                notes=[f"Verified via global catalogue investigation across {', '.join(inv['fields_searched'])}."],
                                trust_label="Catalogue Verified",
                                evidence_status="verified",
                                evidence_findings=inv,
                            )
                        ev_state = "partially_verified" if inv["evidence_status"] == "partially_verified" else "not_verified"
                        clue_note = f" {inv['related_clues'][0]}" if inv["related_clues"] else ""
                        return ActionDecision(
                            action="refuse",
                            answer_text=f"{prod['title']} [{pid}]: {chk.explanation}{clue_note}",
                            cited_product_ids=[pid],
                            matched_products=[prod],
                            notes=[f"Attribute '{chk.key}' not confirmed for {pid} (status: {ev_state})."],
                            trust_label="Information Unavailable",
                            evidence_status=ev_state,
                            evidence_findings=inv,
                        )
                    facts = []
                    if chk.value is not None:
                        facts.append({"product_id": pid, "field": chk.key, "value": chk.value})
                    pols = [chk.policy_citation] if chk.policy_citation else []
                    pr = int(prod["price_inr"])
                    return ActionDecision(
                        action="answer",
                        answer_text=f"{prod['title']} [{pid}]: {chk.explanation} (Price {rupee(pr)}, {prod['stock_status'].replace('_', ' ')}).",
                        cited_product_ids=[pid],
                        cited_policy_sections=pols,
                        stated_prices=[{"product_id": pid, "price_inr": pr}],
                        stated_facts=facts,
                        matched_products=[prod],
                        notes=[f"Attribute '{chk.key}' verified from catalogue."],
                        trust_label="Catalogue Verified",
                        evidence_status="verified",
                        evidence_findings=inv,
                    )
                else:
                    # Context-aware pool selector ("Which one has active noise cancellation?")
                    if parsed.is_pool_selector:
                        yes_prods: List[Tuple[Dict[str, Any], Any]] = []
                        no_prods: List[Dict[str, Any]] = []
                        missing_prods: List[Dict[str, Any]] = []
                        for p, chk in zip(matches, checks):
                            if not chk.present:
                                missing_prods.append(p)
                            elif chk.answer_boolean is False:
                                no_prods.append(p)
                            else:
                                yes_prods.append((p, chk))

                        attr_label = KNOWN_ATTRIBUTE_KEYS.get(keys[0], keys[0].replace("_", " "))
                        if yes_prods:
                            top_yes = yes_prods[:5]
                            cited = [p["product_id"] for p, _ in top_yes]
                            prices = [{"product_id": p["product_id"], "price_inr": int(p["price_inr"])} for p, _ in top_yes]
                            facts = [
                                {"product_id": p["product_id"], "field": chk.key, "value": chk.value}
                                for p, chk in top_yes
                                if chk.value is not None
                            ]
                            desc = "; ".join(f"{p['title']} [{p['product_id']}] ({rupee(p['price_inr'])})" for p, _ in top_yes)
                            extra = (
                                f" (Info unavailable for {len(missing_prods)} other item(s).)"
                                if missing_prods
                                else ""
                            )
                            return ActionDecision(
                                action="answer",
                                answer_text=f"From your current results, {len(yes_prods)} product(s) verify {attr_label}: {desc}.{extra}",
                                cited_product_ids=cited,
                                stated_prices=prices,
                                stated_facts=facts,
                                matched_products=[p for p, _ in top_yes],
                                notes=[f"Pool selector verified {attr_label} across {len(matches)} candidates."],
                                trust_label="Catalogue Verified",
                            )
                        if no_prods and not missing_prods:
                            return ActionDecision(
                                action="answer",
                                answer_text=f"None of the {len(matches)} products list {attr_label} (all explicitly marked No in the catalogue).",
                                cited_product_ids=[p["product_id"] for p in matches[:5]],
                                matched_products=[],
                                notes=[f"All {len(matches)} pool candidates explicitly false for {attr_label}."],
                                trust_label="Catalogue Verified",
                            )
                        return ActionDecision(
                            action="refuse",
                            answer_text=f"I couldn't verify {attr_label.lower()} from the available product information for these items.",
                            cited_product_ids=[],
                            matched_products=[],
                            notes=[f"{attr_label} could not be verified across pool candidates."],
                            trust_label="Information Unavailable",
                        )

                    # Multiple products match: clarify if they differ on the requested attribute!
                    sig_vals = {
                        (chk.present, str(chk.value), chk.answer_boolean)
                        for chk in checks
                    }
                    if len(sig_vals) > 1:
                        attr_name = KNOWN_ATTRIBUTE_KEYS.get(keys[0], keys[0].replace("_", " "))
                        return self._clarify_response(matches, attr_name)
                    # All share exact same status/value
                    chk0 = checks[0]
                    if not chk0.present:
                        return ActionDecision(
                            action="refuse",
                            answer_text=f"None of the {len(matches)} matching catalogue entries specify this attribute ({chk0.explanation}).",
                            cited_product_ids=[p["product_id"] for p in matches[:5]],
                            matched_products=matches[:5],
                            notes=[f"Attribute '{chk0.key}' missing across all {len(matches)} matching products."],
                            trust_label="Information Unavailable",
                        )
                    top = matches[:5]
                    cited = [p["product_id"] for p in top]
                    facts = [
                        {"product_id": p["product_id"], "field": chk.key, "value": chk.value}
                        for p, chk in zip(top, checks[:5])
                        if chk.value is not None
                    ]
                    pols = [chk0.policy_citation] if chk0.policy_citation else []
                    return ActionDecision(
                        action="answer",
                        answer_text=f"All {len(matches)} matching products share the same result — {chk0.explanation} (e.g. {top[0]['title']} [{top[0]['product_id']}]).",
                        cited_product_ids=cited,
                        cited_policy_sections=pols,
                        stated_facts=facts,
                        matched_products=top,
                        notes=[f"All {len(matches)} matches share identical '{chk0.key}' value."],
                        trust_label="Catalogue Verified",
                    )

            # General natural-language attribute/feature question across title, attributes, and description
            prod0 = matches[0]
            pid0 = prod0["product_id"]
            inv = investigate_product_evidence(prod0, raw_query)
            if inv["evidence_status"] == "verified":
                pr0 = int(prod0["price_inr"])
                return ActionDecision(
                    action="answer",
                    answer_text=f"{prod0['title']} [{pid0}]: {inv['summary']} (Price {rupee(pr0)}, {prod0['stock_status'].replace('_', ' ')}).",
                    cited_product_ids=[pid0],
                    stated_prices=[{"product_id": pid0, "price_inr": pr0}],
                    stated_facts=[{"product_id": pid0, "field": "stock_status", "value": prod0["stock_status"]}],
                    matched_products=[prod0],
                    notes=[f"Verified across {', '.join(inv['fields_searched'])}."],
                    trust_label="Catalogue Verified",
                    evidence_status="verified",
                    evidence_findings=inv,
                )
            ev_state = "partially_verified" if inv["evidence_status"] == "partially_verified" else "not_verified"
            msg = (
                f"{prod0['title']} [{pid0}]: {inv['summary']} The exact requested feature is not explicitly confirmed."
                if ev_state == "partially_verified"
                else f"I couldn't verify this detail for {prod0['title']} [{pid0}] from the available catalogue attributes or description."
            )
            return ActionDecision(
                action="refuse",
                answer_text=msg,
                cited_product_ids=[pid0],
                matched_products=[prod0],
                notes=[f"Investigated {', '.join(inv['fields_searched'])}; classification={ev_state}."],
                trust_label="Information Unavailable",
                evidence_status=ev_state,
                evidence_findings=inv,
            )

        # 8. Single-product Lookup (price and/or stock) — Enforce STRICT 3-condition Clarify rule!
        if len(matches) >= 2:
            # Check what the shopper asked: stock, price, or both
            if parsed.asking_stock and not parsed.asking_price:
                distinct_vals = {p["stock_status"] for p in matches}
                diff_label = "stock availability"
            else:
                distinct_vals = {int(p["price_inr"]) for p in matches}
                if parsed.asking_stock:
                    distinct_vals = {(int(p["price_inr"]), p["stock_status"]) for p in matches}
                diff_label = "price" if not parsed.asking_stock else "price and stock status"

            if len(distinct_vals) > 1:
                return self._clarify_response(matches, diff_label)

            # All matching products share the EXACT SAME requested value -> Answer!
            top = matches[:5]
            cited = [p["product_id"] for p in top]
            prices = [{"product_id": p["product_id"], "price_inr": int(p["price_inr"])} for p in top]
            facts = [{"product_id": p["product_id"], "field": "stock_status", "value": p["stock_status"]} for p in top]
            p0 = top[0]
            return ActionDecision(
                action="answer",
                answer_text=(
                    f"All {len(matches)} matching variants (such as {p0['title']} [{p0['product_id']}]) "
                    f"are {rupee(p0['price_inr'])} and currently {p0['stock_status'].replace('_', ' ')}."
                ),
                cited_product_ids=cited,
                stated_prices=prices,
                stated_facts=facts,
                matched_products=top,
                notes=[f"Multiple variants matched ({len(matches)}) but share identical {diff_label}."],
                trust_label="Catalogue Verified",
            )

        # Unique single product match
        prod = matches[0]
        pid = prod["product_id"]
        pr = int(prod["price_inr"])
        mrp = int(prod["mrp_inr"])
        st = prod["stock_status"]
        facts = [{"product_id": pid, "field": "stock_status", "value": st}]
        if mrp > pr:
            mrp_note = f" (MRP {rupee(mrp)}, save {rupee(mrp - pr)})"
        else:
            mrp_note = ""

        specs_note = ""
        wants_specs = bool(re.search(r"\b(?:specs?|specifications?|details?|features?|about)\b", raw_query, re.I))
        if wants_specs:
            attrs = prod.get("attributes") or {}
            spec_bits = []
            for k, v in attrs.items():
                if v is None or v == "":
                    continue
                val_str = ", ".join(str(x) for x in v) if isinstance(v, list) else ("Yes" if v is True else ("No" if v is False else str(v)))
                label = KNOWN_ATTRIBUTE_KEYS.get(k, k.replace("_", " ").title())
                spec_bits.append(f"{label}: {val_str}")
                facts.append({"product_id": pid, "field": k, "value": v})
            if prod.get("rating") is not None:
                spec_bits.append(f"Rating: {prod['rating']}/5 ({prod.get('review_count', 0)} reviews)")
            if spec_bits:
                specs_note = " Verified specs — " + " · ".join(spec_bits[:7]) + "."

        return ActionDecision(
            action="answer",
            answer_text=f"{prod['title']} [{pid}] is {rupee(pr)}{mrp_note} and is currently {st.replace('_', ' ')}.{specs_note}",
            cited_product_ids=[pid],
            stated_prices=[{"product_id": pid, "price_inr": pr}],
            stated_facts=facts,
            matched_products=[prod],
            notes=["Unique catalogue SKU verified."],
            trust_label="Catalogue Verified",
        )
