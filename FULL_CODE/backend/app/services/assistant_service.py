"""Grounded Conversational Assistant Orchestrator for NOCAP CART."""
from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional

from app.conversation.memory import ConversationMemoryManager, ConversationMemoryState
from app.retrieval.catalogue_loader import CatalogueIndex
from app.retrieval.policy_loader import PolicyIndex
from app.retrieval.product_search import ProductSearchEngine
from app.retrieval.query_parser import QueryParser
from app.schemas import (
    ChatResponse,
    ClarificationOption,
    ConversationStateOut,
    EvidenceBundle,
    StatedFact,
    StatedPrice,
)
from app.services.llm_adapter import LocalModelAdapter
from app.services.policy_digest import DIGEST, SECTION_CATEGORY, render_section
from app.services.policy_service import PolicyService
from app.services.response_localizer import localize_response
from app.verification.action_classifier import ActionClassifier
from app.verification.evidence_validator import EvidenceValidator
from app.verification.trust_explainer import (
    build_match_explanation,
    build_verification_summary,
    collect_requested_attr_keys,
)


class AssistantService:
    """Runs the 8-stage grounded Query -> Evidence -> Decision -> Validation pipeline."""

    def __init__(
        self,
        catalogue: CatalogueIndex,
        policy: PolicyIndex,
        repository: Any,
        model_adapter: Optional[LocalModelAdapter] = None,
    ):
        self.cat = catalogue
        self.policy = policy
        self.repo = repository
        self.model_adapter = model_adapter
        self.parser = QueryParser(catalogue)
        self.search_engine = ProductSearchEngine(catalogue)
        self.policy_service = PolicyService(policy)
        self.classifier = ActionClassifier(catalogue, self.search_engine, self.policy_service)
        self.validator = EvidenceValidator(catalogue, policy)

    @staticmethod
    def _detect_topics(parsed: Any, kind: str, validated: Dict[str, Any]) -> List[str]:
        """Human-readable list of what the question was understood to be about."""
        topics: List[str] = []
        if kind in ("product", "mixed"):
            if parsed.intent == "compare":
                topics.append("Product comparison")
            elif parsed.intent == "superlative":
                topics.append("Cheapest / best-priced pick")
            elif parsed.intent == "filter_browse":
                topics.append("Product search")
            elif parsed.intent == "attribute":
                topics.append("Product specification")
            elif parsed.intent == "out_of_catalogue":
                topics.append("Item not in catalogue")
            else:
                topics.append("Product lookup")
            if parsed.asking_price and parsed.intent not in ("compare", "superlative"):
                topics.append("Price")
            if parsed.asking_stock:
                topics.append("Availability")
            if parsed.brand:
                topics.append(f"Brand: {parsed.brand}")
        if kind in ("policy", "mixed"):
            seen: List[str] = []
            for sec in validated.get("cited_policy_sections", []):
                name = SECTION_CATEGORY.get(sec, (None, None))[1]
                if name and name not in seen:
                    seen.append(name)
            topics.extend(f"Policy: {n}" for n in seen)
            if kind == "policy" and not seen:
                topics.append("Policy question")
        return topics

    def process_turn(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        selected_product_id: Optional[str] = None,
        context_product_ids: Optional[List[str]] = None,
        context_query: Optional[str] = None,
        reset_context: bool = False,
        persist: bool = True,
    ) -> ChatResponse:
        t0 = time.perf_counter()
        cid = conversation_id or f"C-{uuid.uuid4().hex[:8].upper()}"

        if persist:
            self.repo.ensure_conversation(cid, title=message[:80])
            state = self.repo.get_conversation_state(cid)
        else:
            state = ConversationMemoryState(conversation_id=cid)

        if reset_context:
            state = ConversationMemoryState(conversation_id=cid)

        # Preserve cross-page Product Discovery / Compare context when navigating back to AI Assistant
        if context_product_ids and not selected_product_id and not state.clarification_state.get("pending"):
            valid_ctx_ids = [pid for pid in context_product_ids if pid and pid in self.cat.by_id]
            if valid_ctx_ids and (
                not state.active_product_ids
                or set(valid_ctx_ids[:5]) != set(state.active_product_ids[:5])
            ):
                state.active_product_ids = valid_ctx_ids
                ctx_subs = list(
                    dict.fromkeys(
                        self.cat.by_id[pid]["sub_category"]
                        for pid in valid_ctx_ids
                        if self.cat.by_id[pid].get("sub_category")
                    )
                )
                if len(ctx_subs) == 1:
                    state.active_sub_category = ctx_subs[0]
                    state.active_category = self.cat.by_id[valid_ctx_ids[0]]["category"]
                if len(valid_ctx_ids) == 1:
                    state.selected_product_id = valid_ctx_ids[0]
                elif state.selected_product_id not in valid_ctx_ids:
                    state.selected_product_id = None

        # Stage 1 & 2: Parse natural-language / Hinglish query & merge multi-turn memory
        parsed_raw = self.parser.parse(message)
        merged_parsed, candidate_pool_ids = ConversationMemoryManager.apply_context(
            state, parsed_raw, selected_product_id=selected_product_id
        )

        # If pool was narrowed during clarification, retrieve over pool
        pool_override = candidate_pool_ids
        if candidate_pool_ids:
            # Ensure clarification pool keeps original attribute/price/stock question
            decision = self.classifier.decide(merged_parsed, message, candidate_pool_ids=pool_override)
        else:
            decision = self.classifier.decide(merged_parsed, message, candidate_pool_ids=None)

        conv_texts = list(state.history_texts) + [message]

        # Localize grounded decision text to match user's detected language ('en', 'hi', 'hinglish')
        localized_text = localize_response(
            lang=parsed_raw.language,
            decision=decision,
            parsed=merged_parsed,
            raw_query=message,
            policy_service=self.policy_service,
            total_catalogue=len(self.cat.products),
        )

        # Stage 6: Strict Evidence & Price Integrity Validation
        validated = self.validator.sanitize_and_validate(
            action=decision.action,
            answer_text=localized_text,
            cited_product_ids=decision.cited_product_ids,
            cited_policy_sections=decision.cited_policy_sections,
            stated_prices=decision.stated_prices,
            stated_facts=decision.stated_facts,
            conv_texts=conv_texts,
        )

        # Update conversation memory
        ConversationMemoryManager.update_state_after_turn(
            state=state,
            parsed=merged_parsed,
            decision_action=validated["action"],
            matched_products=decision.matched_products,
            cited_product_ids=validated["cited_product_ids"],
            clarification_options=decision.clarification_options,
        )

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        tokens_in = 0
        tokens_out = 0

        req_keys = collect_requested_attr_keys(merged_parsed)
        cited_products_out = [
            CatalogueIndex.to_product_out(
                self.cat.by_id[pid],
                verification=build_verification_summary(self.cat.by_id[pid], requested_keys=req_keys),
                match_explanation=build_match_explanation(self.cat.by_id[pid], parsed=merged_parsed),
            )
            for pid in validated["cited_product_ids"]
            if pid in self.cat.by_id
        ]
        policy_recs = self.policy.get_sections(validated["cited_policy_sections"])

        policy_proofs: List[Dict[str, Any]] = []
        if decision.question_kind in ("policy", "mixed"):
            if policy_recs:
                for r in policy_recs:
                    sid = r["section_id"]
                    cat_name = SECTION_CATEGORY.get(sid, (None, r.get("section_name")))[1]
                    sub_name = r.get("subsection_name") or r.get("section_name") or ""
                    digest = DIGEST.get(sid)
                    rendered = render_section(r)
                    policy_proofs.append(
                        {
                            "topic": f"{cat_name} — {sub_name}" if cat_name and sub_name and cat_name != sub_name else (sub_name or cat_name),
                            "section_id": sid,
                            "verified_answer": digest.summary if digest else rendered["official_text"],
                            "conditions": list(digest.points) + list(digest.important) if digest else [],
                            "source": f"Official Store Policy · Section {sid}",
                            "availability_status": "Verified in Official Policy",
                        }
                    )
            elif validated["action"] == "refuse":
                policy_proofs.append(
                    {
                        "topic": "Official Policy Verification",
                        "section_id": None,
                        "verified_answer": "Information not available in our current store policy.",
                        "conditions": [
                            "Please contact our customer support team for clarification.",
                        ],
                        "source": "Official Store Policy",
                        "availability_status": "Information Not Available",
                    }
                )

        trust_label = decision.trust_label
        ev_status = decision.evidence_status
        if validated["action"] == "refuse":
            trust_label = "Information Unavailable"
            if ev_status != "partially_verified":
                ev_status = "not_verified"
        elif validated["action"] == "clarify":
            trust_label = "Needs Clarification"
            ev_status = "partially_verified"
        elif validated["cited_policy_sections"] and not validated["cited_product_ids"]:
            trust_label = "Policy Verified"
            ev_status = "verified"

        evidence_bundle = EvidenceBundle(
            trust_label=trust_label,
            evidence_status=ev_status,
            evidence_findings=decision.evidence_findings,
            question_kind=decision.question_kind,
            detected_topics=self._detect_topics(merged_parsed, decision.question_kind, validated),
            verification_status=(
                "All claims verified against official catalogue & policy; 0 unverified prices."
                if validated["hallucinated_prices_blocked"] == 0
                else "Unverified currency token stripped by EvidenceValidator."
            ),
            matched_count=len(decision.matched_products),
            parsed_constraints={
                "language": parsed_raw.language,
                "intent": merged_parsed.intent,
                "brand": merged_parsed.brand,
                "product_line": merged_parsed.product_line,
                "sub_categories": merged_parsed.sub_categories,
                "colour": merged_parsed.colour,
                "material": merged_parsed.material,
                "gender": merged_parsed.gender,
                "budget_max": merged_parsed.budget_max,
                "budget_min": merged_parsed.budget_min,
                "require_in_stock": merged_parsed.require_in_stock,
                "numeric_filters": merged_parsed.numeric_filters,
                "string_filters": merged_parsed.string_filters,
            },
            cited_products=cited_products_out,
            # Complete official clause text stays available here ("Verified Sources"); the chat
            # message itself only carries the concise, relevant summary.
            policy_records=[
                {
                    "section_id": r["section_id"],
                    "section_name": r["section_name"],
                    "subsection_name": r.get("subsection_name"),
                    "content": r["content"],
                    "official_text": render_section(r)["official_text"],
                }
                for r in policy_recs
            ],
            stated_facts=[StatedFact(**sf) for sf in validated["stated_facts"]],
            stated_prices=[StatedPrice(**sp) for sp in validated["stated_prices"]],
            policy_proofs=policy_proofs,
            notes=decision.notes,
        )

        clar_opts = [ClarificationOption(**opt) for opt in decision.clarification_options]
        state_out = ConversationStateOut(**state.to_dict())

        if persist:
            self.repo.save_turn(
                conversation_id=cid,
                turn_number=state.turn_count,
                user_text=message,
                assistant_payload={
                    "message_text": validated["answer_text"],
                    "action": validated["action"],
                    "cited_product_ids": validated["cited_product_ids"],
                    "cited_policy_sections": validated["cited_policy_sections"],
                    "stated_prices": validated["stated_prices"],
                    "stated_facts": validated["stated_facts"],
                    "evidence": evidence_bundle.model_dump(),
                    "clarification_options": decision.clarification_options,
                    "latency_ms": latency_ms,
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                },
                state=state,
            )

        return ChatResponse(
            conversation_id=cid,
            turn_number=state.turn_count,
            action=validated["action"],
            question_kind=decision.question_kind,
            answer_text=validated["answer_text"],
            cited_product_ids=validated["cited_product_ids"],
            cited_policy_sections=validated["cited_policy_sections"],
            stated_prices=[StatedPrice(**sp) for sp in validated["stated_prices"]],
            stated_facts=[StatedFact(**sf) for sf in validated["stated_facts"]],
            products=cited_products_out,
            clarification_options=clar_opts,
            evidence=evidence_bundle,
            state=state_out,
            latency_ms=latency_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
        )
