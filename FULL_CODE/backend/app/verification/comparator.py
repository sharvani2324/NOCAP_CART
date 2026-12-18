"""Deterministic Product Comparison Engine & Priority Intelligence."""
from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.retrieval.attribute_engine import KNOWN_ATTRIBUTE_KEYS, AttributeEngine
from app.retrieval.catalogue_loader import CatalogueIndex, extract_product_materials
from app.retrieval.query_parser import QueryParser
from app.schemas import CompareResponse, ComparisonRow
from app.verification.trust_explainer import build_verification_summary


CORE_COMPARE_FIELDS = [
    ("product_id", "Product ID"),
    ("price_inr", "Selling Price (INR)"),
    ("mrp_inr", "MRP (INR)"),
    ("discount_inr", "Discount (INR)"),
    ("stock_status", "Stock Status"),
    ("brand", "Brand"),
    ("category", "Category"),
    ("sub_category", "Sub-Category"),
    ("rating", "Customer Rating"),
    ("review_count", "Review Count"),
]


class ProductComparator:
    """Compares 2+ verified products strictly using catalogue fields (no LLM arithmetic)."""

    def __init__(self, catalogue: CatalogueIndex):
        self.cat = catalogue

    @staticmethod
    def _short_name(p: Dict[str, Any]) -> str:
        return f"{p['title']} ({p['product_id']})"

    def _build_intelligence(
        self,
        products: List[Dict[str, Any]],
        rows: List[ComparisonRow],
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        intelligence: List[str] = []
        unverified: List[Dict[str, Any]] = []

        distinct_cats = list(dict.fromkeys(p.get("category") or "" for p in products if p.get("category")))
        distinct_subs = list(dict.fromkeys(p.get("sub_category") or "" for p in products if p.get("sub_category")))
        if len(distinct_subs) > 1 or len(distinct_cats) > 1:
            intelligence.append(
                f"Cross-category comparison ({' vs '.join(distinct_subs)}): shared attributes (price, MRP, discount, stock, rating, warranty, brand) are compared directly, while category-specific attributes are noted where applicable."
            )

        # 1. Price intelligence
        min_p = min(int(p["price_inr"]) for p in products)
        max_p = max(int(p["price_inr"]) for p in products)
        if min_p == max_p:
            intelligence.append(f"All compared products share the same price of ₹{min_p:,}.")
        else:
            cheapest = [p for p in products if int(p["price_inr"]) == min_p]
            diff = max_p - min_p
            intelligence.append(
                f"{', '.join(self._short_name(p) for p in cheapest)} is cheaper by ₹{diff:,} "
                f"(₹{min_p:,} vs highest ₹{max_p:,})."
            )

        # 2. Warranty intelligence (checks catalogue warranty_months + applies Policy 3.1 when absent)
        warranties: List[Tuple[Dict[str, Any], int]] = []
        warranty_text_items: List[Tuple[Dict[str, Any], str]] = []
        no_warranty_prods: List[Dict[str, Any]] = []
        for p in products:
            w_status, w_val, w_expl = AttributeEngine.investigate_warranty(p)
            if w_status == "verified" and w_val is not None:
                try:
                    warranties.append((p, int(w_val)))
                except (TypeError, ValueError):
                    warranty_text_items.append((p, w_expl))
            else:
                no_warranty_prods.append(p)

        if warranties:
            max_w = max(w for _, w in warranties)
            min_w = min(w for _, w in warranties)
            best_w = [p for p, w in warranties if w == max_w]
            if len(warranties) == len(products) and max_w > min_w:
                intelligence.append(
                    f"{', '.join(self._short_name(p) for p in best_w)} has a longer verified warranty "
                    f"({max_w} months vs {min_w} months)."
                )
            elif no_warranty_prods:
                intelligence.append(
                    f"{', '.join(self._short_name(p) for p in best_w)} lists a {max_w}-month brand warranty; "
                    f"{', '.join(self._short_name(mp) for mp in no_warranty_prods)} does not include a brand warranty (according to Policy 3.1)."
                )
        elif warranty_text_items:
            intelligence.append("; ".join(f"{self._short_name(p)}: {expl}" for p, expl in warranty_text_items) + ".")
        elif no_warranty_prods:
            intelligence.append(
                "These products do not include a brand warranty, according to Policy 3.1 (covered by the 30-day return policy under Section 1)."
            )

        # 3. Numeric performance/spec comparisons (battery, wattage, capacity, thickness)
        for key, unit, noun in (
            ("battery_life_hours", "hrs", "longer verified battery life"),
            ("runtime_min", "min", "longer verified runtime"),
            ("wattage_w", "W", "higher wattage"),
            ("output_w", "W", "higher output power"),
            ("capacity_l", "L", "larger capacity"),
            ("capacity_ml", "ml", "larger capacity"),
            ("thickness_mm", "mm", "greater thickness"),
        ):
            present_vals: List[Tuple[Dict[str, Any], float]] = []
            missing_prods: List[Dict[str, Any]] = []
            for p in products:
                ok, val = AttributeEngine.get_field(p, key)
                if ok and val is not None:
                    try:
                        present_vals.append((p, float(val)))
                    except (TypeError, ValueError):
                        missing_prods.append(p)
                else:
                    missing_prods.append(p)
            if present_vals:
                top_v = max(v for _, v in present_vals)
                low_v = min(v for _, v in present_vals)
                top_prods = [p for p, v in present_vals if v == top_v]
                if len(present_vals) == len(products) and top_v > low_v:
                    intelligence.append(
                        f"{', '.join(self._short_name(p) for p in top_prods)} offers {noun} "
                        f"({top_v:g} {unit} vs {low_v:g} {unit})."
                    )
                elif missing_prods:
                    label = KNOWN_ATTRIBUTE_KEYS.get(key, key.replace("_", " "))
                    intelligence.append(
                        f"{label} is documented for {', '.join(self._short_name(p) for p, _ in present_vals)} "
                        f"({top_v:g} {unit}); not provided for {', '.join(self._short_name(mp) for mp in missing_prods)}."
                    )

        # 4. Material comparison
        mat_map = {p["product_id"]: extract_product_materials(p.get("attributes") or {}) for p in products}
        if any(mat_map.values()):
            mat_strs = {tuple(v) for v in mat_map.values()}
            if len(mat_strs) > 1:
                parts = [
                    f"{self._short_name(p)}: {', '.join(mat_map[p['product_id']]) if mat_map[p['product_id']] else 'not provided in catalogue'}"
                    for p in products
                ]
                intelligence.append(f"Materials differ — {'; '.join(parts)}.")

        # 5. Rating comparison (only when documented)
        rated = [(p, float(p["rating"])) for p in products if p.get("rating") is not None]
        if len(rated) == len(products):
            top_r = max(r for _, r in rated)
            low_r = min(r for _, r in rated)
            if top_r > low_r:
                best_r = [p for p, r in rated if r == top_r]
                intelligence.append(
                    f"{', '.join(self._short_name(p) for p in best_r)} has a higher verified rating "
                    f"({top_r:.1f}/5 vs {low_r:.1f}/5)."
                )
        elif rated:
            unrated = [self._short_name(p) for p in products if p.get("rating") is None]
            intelligence.append(f"Customer rating is not provided for {', '.join(unrated)} in the available catalogue.")

        # 6. Collect WHAT WE COULDN'T VERIFY (clear Not Applicable vs Not Specified explanations)
        core_skip = {"price_inr", "mrp_inr", "discount_inr", "stock_status", "brand", "category", "sub_category", "review_count"}
        by_pid = {p["product_id"]: p for p in products}
        size_fields = {"sizes", "bed_size", "bat_size", "ball_size", "luggage_size"}
        subcat_keys_map = getattr(self.cat, "subcat_attribute_keys", {})

        for row in rows:
            if row.field in core_skip:
                continue
            missing_ids = [
                pid for pid, val in row.values.items() if val == "Not specified in catalogue."
            ]
            if not missing_ids:
                continue

            label_disp = "Size" if row.field in size_fields else row.label
            if row.field == "warranty_months":
                note = (
                    "These products do not include a brand warranty, according to Policy 3.1."
                    if len(missing_ids) == len(products)
                    else f"{', '.join(self._short_name(by_pid[pid]) for pid in missing_ids)} does not include a brand warranty, according to Policy 3.1."
                )
            else:
                not_applicable_titles: List[str] = []
                not_provided_titles: List[str] = []
                for pid in missing_ids:
                    prod_obj = by_pid[pid]
                    if row.field in ("rating", "product_id") or not subcat_keys_map:
                        not_provided_titles.append(self._short_name(prod_obj))
                    else:
                        app_keys = subcat_keys_map.get(prod_obj["sub_category"], set())
                        if row.field not in app_keys:
                            not_applicable_titles.append(self._short_name(prod_obj))
                        else:
                            not_provided_titles.append(self._short_name(prod_obj))

                note_parts: List[str] = []
                if not_applicable_titles:
                    target_str = (
                        "this type of product"
                        if len(not_applicable_titles) == len(products)
                        else ", ".join(not_applicable_titles)
                    )
                    note_parts.append(f"{label_disp} is not applicable to {target_str} and is not specified in the product catalogue.")
                if not_provided_titles:
                    if row.field == "rating":
                        note_parts.append(
                            "No customer rating is available in the catalogue."
                            if len(not_provided_titles) == len(products)
                            else f"No customer rating is available for {', '.join(not_provided_titles)}."
                        )
                    elif len(not_provided_titles) == len(products):
                        note_parts.append(f"{label_disp} is not specified in the product catalogue.")
                    else:
                        note_parts.append(f"{label_disp} is not specified in the product catalogue for {', '.join(not_provided_titles)}.")
                note = " ".join(note_parts)

            unverified.append(
                {
                    "field": row.field,
                    "label": row.label,
                    "missing_product_ids": missing_ids,
                    "note": note,
                }
            )

        return intelligence, unverified

    def _evaluate_priorities(
        self,
        products: List[Dict[str, Any]],
        priority_query: str,
    ) -> Dict[str, Any]:
        """Deterministically evaluate compared products against customer-stated priorities."""
        parsed = QueryParser(self.cat).parse(priority_query)
        low = priority_query.lower()

        priorities: List[str] = []
        scores: Dict[str, float] = {p["product_id"]: 0.0 for p in products}
        reasons_by_pid: Dict[str, List[str]] = {p["product_id"]: [] for p in products}
        unavailable_notes: List[str] = []

        want_cheaper = bool(re.search(r"\b(?:cheap(?:er|est)?|low(?:er|est)?\s*price|budget|affordable|sasta|sasti|kam\s*price)\b", low))
        if want_cheaper:
            priorities.append("Lower price")
            min_p = min(int(p["price_inr"]) for p in products)
            max_p = max(int(p["price_inr"]) for p in products)
            for p in products:
                pid = p["product_id"]
                pr = int(p["price_inr"])
                if pr == min_p:
                    scores[pid] += 2.0
                    reasons_by_pid[pid].append(f"Lowest price at ₹{pr:,}")
                elif max_p > min_p:
                    scores[pid] += round((max_p - pr) / (max_p - min_p), 2)

        if parsed.budget_max is not None:
            priorities.append(f"Budget ≤ ₹{parsed.budget_max:,}")
            for p in products:
                pid = p["product_id"]
                pr = int(p["price_inr"])
                if pr <= parsed.budget_max:
                    scores[pid] += 1.5
                    reasons_by_pid[pid].append(f"Within ₹{parsed.budget_max:,} budget (₹{pr:,})")
                else:
                    scores[pid] -= 2.0

        if parsed.material:
            priorities.append(f"Material: {parsed.material}")
            for p in products:
                pid = p["product_id"]
                mats = [m.lower() for m in extract_product_materials(p.get("attributes") or {})]
                if not mats:
                    unavailable_notes.append(f"Material is unavailable for {pid}.")
                elif parsed.material.lower() in mats:
                    scores[pid] += 2.5
                    reasons_by_pid[pid].append(f"Matches requested {parsed.material} material")

        if parsed.colour:
            priorities.append(f"Colour: {parsed.colour}")
            for p in products:
                pid = p["product_id"]
                col = str((p.get("attributes") or {}).get("colour") or "").strip().lower()
                if not col:
                    unavailable_notes.append(f"Colour is unavailable for {pid}.")
                elif col == parsed.colour.lower():
                    scores[pid] += 1.5
                    reasons_by_pid[pid].append(f"Matches {parsed.colour} colour")

        want_warranty = bool(re.search(r"\bwarranty|guarantee\b", low))
        if want_warranty:
            priorities.append("Longer verified warranty")
            w_vals = []
            for p in products:
                ok, val = AttributeEngine.get_field(p, "warranty_months")
                if ok and val is not None:
                    w_vals.append((p["product_id"], int(val)))
                else:
                    unavailable_notes.append(f"Warranty is unavailable for {p['product_id']}.")
            if w_vals:
                max_w = max(w for _, w in w_vals)
                for pid, w in w_vals:
                    if w == max_w:
                        scores[pid] += 2.0
                        reasons_by_pid[pid].append(f"Longest verified warranty ({w} months)")

        want_battery = bool(re.search(r"\bbattery|backup|runtime\b", low))
        if want_battery:
            priorities.append("Longer verified battery life")
            b_vals = []
            for p in products:
                ok, val = AttributeEngine.get_field(p, "battery_life_hours")
                if not ok:
                    ok, val = AttributeEngine.get_field(p, "runtime_min")
                if ok and val is not None:
                    b_vals.append((p["product_id"], float(val)))
                else:
                    unavailable_notes.append(f"Battery life is unavailable for {p['product_id']}.")
            if b_vals:
                max_b = max(b for _, b in b_vals)
                for pid, b in b_vals:
                    if b == max_b:
                        scores[pid] += 2.0
                        reasons_by_pid[pid].append(f"Highest verified battery rating ({b:g})")

        want_rating = bool(re.search(r"\brating|rated|reviews?\b", low))
        if want_rating:
            priorities.append("Higher customer rating")
            r_vals = []
            for p in products:
                if p.get("rating") is not None:
                    r_vals.append((p["product_id"], float(p["rating"])))
                else:
                    unavailable_notes.append(f"Rating is unavailable for {p['product_id']}.")
            if r_vals:
                max_r = max(r for _, r in r_vals)
                for pid, r in r_vals:
                    if r == max_r:
                        scores[pid] += 1.5
                        reasons_by_pid[pid].append(f"Highest verified rating ({r:.1f}/5)")

        want_stock = bool(parsed.require_in_stock or re.search(r"\bin\s*stock|available|availability\b", low))
        if want_stock:
            priorities.append("In-stock availability")
            for p in products:
                pid = p["product_id"]
                if p["stock_status"] != "out_of_stock":
                    scores[pid] += 1.5
                    reasons_by_pid[pid].append(f"Available ({p['stock_status'].replace('_', ' ')})")

        if parsed.requested_attribute and not (want_warranty or want_battery or want_rating):
            keys, mode = parsed.requested_attribute
            attr_label = KNOWN_ATTRIBUTE_KEYS.get(keys[0], keys[0].replace("_", " ").title())
            priorities.append(attr_label)
            for p in products:
                chk = AttributeEngine.check_product_attribute(p, keys, mode, priority_query)
                if not chk.present:
                    unavailable_notes.append(f"{attr_label} is unavailable for {p['product_id']}.")
                elif chk.answer_boolean is True or (chk.answer_boolean is None and chk.value is not None):
                    scores[p["product_id"]] += 2.0
                    reasons_by_pid[p["product_id"]].append(chk.explanation)

        if not priorities:
            return {
                "priority_query": priority_query,
                "extracted_priorities": [],
                "best_match_product_ids": [],
                "explanation": (
                    "Please mention a specific priority such as cheaper price, cotton material, warranty, "
                    "battery life, water resistance, or stock availability so I can rank strictly on verified facts."
                ),
                "verified_reasons": [],
                "unavailable_notes": [],
            }

        max_score = max(scores.values())
        if max_score <= 0:
            return {
                "priority_query": priority_query,
                "extracted_priorities": priorities,
                "best_match_product_ids": [],
                "explanation": "None of the compared products have verified evidence satisfying those stated priorities.",
                "verified_reasons": [],
                "unavailable_notes": list(dict.fromkeys(unavailable_notes)),
            }

        winners = [p for p in products if scores[p["product_id"]] == max_score]
        winner_ids = [p["product_id"] for p in winners]
        verified_reasons = [
            f"{p['title']} ({p['product_id']}): {'; '.join(reasons_by_pid[p['product_id']])}"
            for p in winners
            if reasons_by_pid[p["product_id"]]
        ]
        explanation = (
            f"Best match for your stated priorities ({', '.join(priorities)}): "
            + ", ".join(self._short_name(p) for p in winners)
            + "."
        )
        return {
            "priority_query": priority_query,
            "extracted_priorities": priorities,
            "best_match_product_ids": winner_ids,
            "explanation": explanation,
            "verified_reasons": verified_reasons,
            "unavailable_notes": list(dict.fromkeys(unavailable_notes)),
        }

    def compare(self, product_ids: List[str], priority_query: Optional[str] = None) -> CompareResponse:
        products = [self.cat.by_id[pid] for pid in product_ids if pid in self.cat.by_id]
        if len(products) < 2:
            raise ValueError("At least 2 valid catalogue product IDs are required for comparison.")

        attr_keys: List[str] = []
        seen_keys = set()
        for p in products:
            for k in (p.get("attributes") or {}).keys():
                if k not in seen_keys:
                    seen_keys.add(k)
                    attr_keys.append(k)

        rows: List[ComparisonRow] = []
        for field, label in CORE_COMPARE_FIELDS:
            vals: Dict[str, Any] = {}
            known_vals: List[Any] = []
            for p in products:
                present, val = AttributeEngine.get_field(p, field)
                vals[p["product_id"]] = val if present else "Not specified in catalogue."
                if present:
                    known_vals.append(val)
            all_known = len(known_vals) == len(products)
            differs = len({str(v) for v in vals.values()}) > 1
            rows.append(ComparisonRow(field=field, label=label, values=vals, all_known=all_known, values_differ=differs))

        for k in sorted(attr_keys):
            label = KNOWN_ATTRIBUTE_KEYS.get(k, k.replace("_", " ").title())
            vals = {}
            known_vals = []
            for p in products:
                present, val = AttributeEngine.get_field(p, k)
                vals[p["product_id"]] = val if present else "Not specified in catalogue."
                if present:
                    known_vals.append(val)
            all_known = len(known_vals) == len(products)
            differs = len({str(v) for v in vals.values()}) > 1
            rows.append(ComparisonRow(field=k, label=label, values=vals, all_known=all_known, values_differ=differs))

        summary: List[str] = []
        min_price = min(int(p["price_inr"]) for p in products)
        max_price = max(int(p["price_inr"]) for p in products)
        cheapest = [p for p in products if int(p["price_inr"]) == min_price]
        if min_price == max_price:
            summary.append(f"All compared products have the same selling price of ₹{min_price:,}.")
        else:
            cheapest_desc = ", ".join(f"{p['title']} ({p['product_id']})" for p in cheapest)
            summary.append(f"Lowest price: {cheapest_desc} at ₹{min_price:,} (vs highest ₹{max_price:,}).")

        in_stock_prods = [p for p in products if p["stock_status"] != "out_of_stock"]
        out_stock_prods = [p for p in products if p["stock_status"] == "out_of_stock"]
        if out_stock_prods and in_stock_prods:
            summary.append(
                f"Availability: {len(in_stock_prods)} available ({', '.join(p['product_id'] for p in in_stock_prods)}), "
                f"{len(out_stock_prods)} out of stock ({', '.join(p['product_id'] for p in out_stock_prods)})."
            )

        rated = [p for p in products if p.get("rating") is not None]
        if len(rated) == len(products):
            top_r = max(float(p["rating"]) for p in rated)
            best_rated = [p for p in rated if float(p["rating"]) == top_r]
            if len(best_rated) < len(products):
                summary.append(
                    f"Highest catalogue rating: {', '.join(p['product_id'] for p in best_rated)} ({top_r:.1f}/5)."
                )

        differing_attrs = [
            r.label for r in rows
            if r.field not in {f for f, _ in CORE_COMPARE_FIELDS} and r.all_known and r.values_differ
        ]
        if differing_attrs:
            summary.append(f"Verified attribute differences: {', '.join(differing_attrs[:6])}.")

        intelligence, unverified_specs = self._build_intelligence(products, rows)
        priority_rec = (
            self._evaluate_priorities(products, priority_query.strip())
            if priority_query and priority_query.strip()
            else None
        )

        products_out = [
            CatalogueIndex.to_product_out(p, verification=build_verification_summary(p))
            for p in products
        ]

        return CompareResponse(
            comparison_id=f"CMP-{uuid.uuid4().hex[:8].upper()}",
            products=products_out,
            rows=rows,
            summary_points=summary,
            comparison_intelligence=intelligence,
            unverified_specs=unverified_specs,
            priority_recommendation=priority_rec,
            evidence_note=(
                "All compared values are computed deterministically from the official catalogue. "
                "Missing attributes are marked 'Not specified in catalogue.' and never treated as negative."
            ),
        )
