"""Multi-Turn Conversation Memory & Requirement Merging Engine."""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.retrieval.query_parser import ParsedQuery


@dataclass
class ConversationMemoryState:
    conversation_id: str
    turn_count: int = 0
    active_category: Optional[str] = None
    active_sub_category: Optional[str] = None
    active_brand: Optional[str] = None
    budget_max: Optional[int] = None
    budget_min: Optional[int] = None
    required_attributes: Dict[str, Any] = field(default_factory=dict)
    optional_preferences: Dict[str, Any] = field(default_factory=dict)
    selected_product_id: Optional[str] = None
    clarification_state: Dict[str, Any] = field(default_factory=dict)
    active_product_ids: List[str] = field(default_factory=list)
    active_comparison_ids: List[str] = field(default_factory=list)
    history_texts: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conversation_id": self.conversation_id,
            "active_category": self.active_category,
            "active_sub_category": self.active_sub_category,
            "active_brand": self.active_brand,
            "budget_max": self.budget_max,
            "budget_min": self.budget_min,
            "required_attributes": self.required_attributes,
            "optional_preferences": self.optional_preferences,
            "selected_product_id": self.selected_product_id,
            "clarification_state": self.clarification_state,
            "active_product_ids": self.active_product_ids,
            "active_comparison_ids": self.active_comparison_ids,
        }


class ConversationMemoryManager:
    """Maintains multi-turn constraints, clarification pools, and selected SKUs."""

    PRONOUN_REF_RE = re.compile(
        r"\b(?:this\s*product|this\s*one|this\s*item|it|its|ye\s*product|is\s*me|isme|iska|iski|iske|"
        r"inme|inmein|unme|uska|uski|uske|usme|ye\s*wala|yeh\s*wala|kaunsa|kaunsi|kaunse)\b",
        re.I,
    )

    @classmethod
    def apply_context(
        cls,
        state: ConversationMemoryState,
        parsed: ParsedQuery,
        selected_product_id: Optional[str] = None,
    ) -> Tuple[ParsedQuery, Optional[List[str]]]:
        """Merge prior conversation context into current ParsedQuery when appropriate.

        Returns (merged_parsed_query, optional_candidate_pool_ids).
        """
        merged = copy.deepcopy(parsed)
        candidate_pool: Optional[List[str]] = None

        # Explicit product selection (UI Ask button, clarification option, or explicit SKU in query)
        if selected_product_id:
            pending_cands = state.clarification_state.get("candidate_ids") or []
            is_clarification_pick = bool(
                state.clarification_state.get("pending") and selected_product_id in pending_cands
            )
            is_ask_card_lookup = bool(merged.asking_price and merged.asking_stock)

            if not is_clarification_pick and state.selected_product_id != selected_product_id:
                # Switching to a specific product must clear unrelated filters/constraints from earlier turns
                state.active_category = None
                state.active_sub_category = None
                state.active_brand = None
                state.budget_max = None
                state.budget_min = None
                state.required_attributes = {}
                state.clarification_state = {"pending": False}

            merged.explicit_sku_ids = [selected_product_id]
            merged.out_of_catalogue_reason = None
            merged.brand = None
            merged.product_line = None
            merged.sub_categories = []
            merged.colour = None
            merged.material = None
            merged.gender = None
            merged.budget_max = None
            merged.budget_min = None
            merged.numeric_filters = {}
            merged.string_filters = {}
            merged.discovery_attributes = []
            if is_ask_card_lookup:
                merged.intent = "lookup"
                merged.requested_attribute = None

            state.selected_product_id = selected_product_id
            if is_clarification_pick and not merged.requested_attribute:
                # Carry over the original intent (lookup price/stock or attribute)
                if state.clarification_state.get("asking_stock"):
                    merged.asking_stock = True
                if state.clarification_state.get("asking_price"):
                    merged.asking_price = True
                if state.clarification_state.get("requested_attribute"):
                    merged.requested_attribute = tuple(state.clarification_state["requested_attribute"])
                    merged.intent = "attribute"
            return merged, [selected_product_id]

        # Compare follow-up referencing the currently selected single product ("Compare it with another...")
        if (
            state.selected_product_id
            and merged.intent == "compare"
            and len(merged.explicit_sku_ids) < 2
            and not merged.compare_segments
        ):
            merged.explicit_sku_ids = [state.selected_product_id]
            if not merged.sub_categories and state.active_sub_category:
                merged.sub_categories = list(state.active_sub_category.split("|"))
            return merged, None

        if merged.intent == "out_of_catalogue":
            # Allow multi-turn bag/sleeve laptop-compatibility refinements like "17 inch wala laptop aana chahiye"
            if (
                state.active_sub_category
                and any(sub in state.active_sub_category for sub in ("Backpacks", "Laptop Sleeves"))
                and re.search(r"\blaptop\b", merged.normalized_text, re.I)
                and (merged.numeric_filters.get("fits_laptop_min") or re.search(r"\b(?:inch|aayega|fit|size|aana|runs|comes)\b", merged.normalized_text, re.I))
            ):
                merged.out_of_catalogue_reason = None
                merged.intent = "filter_browse"
                merged.is_followup_modifier = True
                if m_in := re.search(r"\b(\d+(?:\.\d+)?)\s*inch\b", merged.normalized_text, re.I):
                    merged.numeric_filters["fits_laptop_min"] = float(m_in.group(1))
            # Allow pure follow-ups (e.g., "inme se sabse sasti wali kitne ki hai" / "इनमें सबसे सस्ता कौन सा है?") when active search exists
            elif (
                (state.active_product_ids or state.active_sub_category)
                and (cls.PRONOUN_REF_RE.search(merged.normalized_text) or merged.sort_by is not None)
                and not re.search(r"\b(?:iphone|laptop|phone|tv|fridge|ac|treadmill|cycle|bike|car|noodles|crocin|paracetamol|payal|jewellery)\b", merged.normalized_text, re.I)
            ):
                merged.out_of_catalogue_reason = None
                merged.intent = "superlative" if merged.sort_by else "filter_browse"
                merged.is_followup_modifier = True
            else:
                return merged, None

        # Case 1: Pending clarification from previous turn
        if state.clarification_state.get("pending") and state.clarification_state.get("candidate_ids"):
            cands = list(state.clarification_state["candidate_ids"])
            has_refinement = bool(
                merged.colour
                or merged.material
                or merged.gender
                or merged.brand
                or merged.numeric_filters
                or merged.string_filters
                or merged.budget_max
                or merged.is_followup_modifier
            )
            if has_refinement and not merged.sub_categories:
                candidate_pool = cands
                # Restore what the original clarified question was asking
                if state.clarification_state.get("asking_stock") and not merged.asking_price:
                    merged.asking_stock = True
                if state.clarification_state.get("asking_price"):
                    merged.asking_price = True
                if state.clarification_state.get("requested_attribute") and not merged.requested_attribute:
                    merged.requested_attribute = tuple(state.clarification_state["requested_attribute"])
                    merged.intent = "attribute"
                else:
                    merged.intent = "lookup"
                return merged, candidate_pool

        # Case 2a: Ordinal product reference ("Does the first one have a fingerprint sensor?", "second one")
        if (
            merged.ordinal_index is not None
            and state.active_product_ids
            and not merged.brand
            and not merged.product_line
            and not merged.sub_categories
        ):
            idx = merged.ordinal_index
            if idx == -1:
                idx = len(state.active_product_ids) - 1
            if 0 <= idx < len(state.active_product_ids):
                target_pid = state.active_product_ids[idx]
                merged.explicit_sku_ids = [target_pid]
                state.selected_product_id = target_pid
                return merged, [target_pid]

        # Case 2: Referencing previously selected single product ("What is its battery life?", "Does it support Bluetooth?")
        if state.selected_product_id:
            starts_new_search = bool(
                merged.sub_categories
                or merged.brand
                or merged.product_line
                or merged.budget_max is not None
                or merged.intent in ("filter_browse", "out_of_catalogue", "compare")
                or (len(merged.explicit_sku_ids) >= 1 and merged.explicit_sku_ids[0] != state.selected_product_id)
            )
            if not starts_new_search and (
                cls.PRONOUN_REF_RE.search(merged.normalized_text)
                or re.search(r"\bthis\b", merged.normalized_text, re.I)
                or merged.intent == "attribute"
                or merged.asking_price
                or merged.asking_stock
                or merged.unanswerable_topic is not None
            ):
                merged.explicit_sku_ids = [state.selected_product_id]
                merged.colour = None
                merged.material = None
                merged.gender = None
                merged.numeric_filters = {}
                merged.string_filters = {}
                return merged, [state.selected_product_id]
            if starts_new_search:
                state.selected_product_id = None

        # Case 2b: Pool-selector follow-up over previously retrieved product IDs
        # e.g. "Which one has active noise cancellation?" / "Then which one has the longest battery life?"
        if (
            state.active_product_ids
            and not merged.brand
            and not merged.product_line
            and not merged.sub_categories
            and (merged.is_pool_selector or (merged.intent in ("attribute", "superlative") and state.turn_count > 0 and not state.selected_product_id))
        ):
            if state.active_sub_category and not merged.is_pool_selector:
                merged.sub_categories = list(state.active_sub_category.split("|"))
            if state.active_brand:
                merged.brand = state.active_brand
            if merged.budget_max is None and state.budget_max is not None:
                merged.budget_max = state.budget_max
            if merged.budget_min is None and state.budget_min is not None:
                merged.budget_min = state.budget_min
            merged.is_followup_modifier = True
            return merged, list(state.active_product_ids)

        # Case 3: Multi-turn search/filter funnel ("6 mm yoga mat" -> "TPE wali 600 ke andar" -> "cheapest")
        has_wala_brand_refinement = bool(
            re.search(r"\b(?:wala|wali|wale)\b", merged.normalized_text, re.I)
            and not merged.sub_categories
            and state.active_sub_category
        )
        is_funnel_followup = (
            merged.is_followup_modifier
            or has_wala_brand_refinement
            or bool(cls.PRONOUN_REF_RE.search(merged.normalized_text))
            or (
                state.active_product_ids
                and not merged.brand
                and not merged.product_line
                and not merged.sub_categories
                and (
                    merged.intent in ("superlative", "filter_browse")
                    or merged.colour is not None
                    or merged.material is not None
                    or merged.budget_max is not None
                    or bool(merged.numeric_filters)
                    or bool(merged.string_filters)
                )
            )
        )

        if is_funnel_followup and (state.active_sub_category or state.active_product_ids or state.required_attributes):
            if not merged.sub_categories and state.active_sub_category:
                merged.sub_categories = list(state.active_sub_category.split("|"))
            if not merged.brand and state.active_brand:
                merged.brand = state.active_brand
            if merged.budget_max is None and state.budget_max is not None:
                merged.budget_max = state.budget_max
            if merged.budget_min is None and state.budget_min is not None:
                merged.budget_min = state.budget_min

            req = state.required_attributes or {}
            if not merged.colour and req.get("colour"):
                merged.colour = req["colour"]
            if not merged.material and req.get("material"):
                merged.material = req["material"]
            if not merged.gender and req.get("gender"):
                merged.gender = req["gender"]
            for k, v in (req.get("numeric_filters") or {}).items():
                merged.numeric_filters.setdefault(k, v)
            for k, v in (req.get("string_filters") or {}).items():
                merged.string_filters.setdefault(k, v)

            if state.active_product_ids and merged.intent in ("superlative", "filter_browse"):
                # Further refine from previous active pool when narrowing
                candidate_pool = None  # Re-apply cumulative filters cleanly across full catalogue!

        return merged, candidate_pool

    @staticmethod
    def update_state_after_turn(
        state: ConversationMemoryState,
        parsed: ParsedQuery,
        decision_action: str,
        matched_products: List[Dict[str, Any]],
        cited_product_ids: List[str],
        clarification_options: List[Dict[str, Any]],
    ) -> None:
        """Persist updated constraints and clarification state cleanly."""
        state.turn_count += 1
        state.history_texts.append(parsed.raw_text)

        if decision_action == "refuse" and parsed.intent == "out_of_catalogue":
            # Never poison future turns with out-of-catalogue failed context
            state.clarification_state = {}
            return

        if parsed.sub_categories:
            state.active_sub_category = "|".join(parsed.sub_categories)
        if parsed.brand:
            state.active_brand = parsed.brand
        if parsed.budget_max is not None:
            state.budget_max = parsed.budget_max
        if parsed.budget_min is not None:
            state.budget_min = parsed.budget_min

        req = dict(state.required_attributes or {})
        if parsed.colour:
            req["colour"] = parsed.colour
        if parsed.material:
            req["material"] = parsed.material
        if parsed.gender:
            req["gender"] = parsed.gender
        if parsed.numeric_filters:
            nf = dict(req.get("numeric_filters") or {})
            nf.update(parsed.numeric_filters)
            req["numeric_filters"] = nf
        if parsed.string_filters:
            sf = dict(req.get("string_filters") or {})
            sf.update(parsed.string_filters)
            req["string_filters"] = sf
        state.required_attributes = req

        if decision_action == "clarify":
            state.clarification_state = {
                "pending": True,
                "candidate_ids": [p["product_id"] for p in matched_products] if matched_products else cited_product_ids,
                "asking_price": parsed.asking_price,
                "asking_stock": parsed.asking_stock,
                "requested_attribute": list(parsed.requested_attribute) if parsed.requested_attribute else None,
            }
            state.active_product_ids = list(cited_product_ids)
        else:
            state.clarification_state = {"pending": False}
            if matched_products:
                state.active_category = matched_products[0]["category"]
                distinct_subs = list(dict.fromkeys(p["sub_category"] for p in matched_products if p.get("sub_category")))
                if len(distinct_subs) == 1:
                    state.active_sub_category = distinct_subs[0]
                elif not state.active_sub_category:
                    state.active_sub_category = "|".join(distinct_subs)
                state.active_product_ids = [p["product_id"] for p in matched_products]
                if len(matched_products) == 1:
                    state.selected_product_id = matched_products[0]["product_id"]
