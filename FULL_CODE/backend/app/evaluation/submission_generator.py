"""Official R3 Submission Generator (writes schema-validated JSONL for evaluate.py)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import pandas as pd

from app.conversation.memory import ConversationMemoryState
from app.services.assistant_service import AssistantService


def generate_predictions_file(
    assistant: AssistantService,
    questions_csv: Path,
    out_jsonl: Path,
) -> List[dict]:
    """Run NOCAP CART assistant over questions CSV in conversation/turn order and save JSONL."""
    df = pd.read_csv(questions_csv, dtype=str).sort_values(["conversation_id", "turn"], key=lambda s: s.astype(int) if s.name == "turn" else s)
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)

    # Fresh isolated memory per conversation_id (persist=False keeps DB clean during batch eval)
    conv_states: Dict[str, ConversationMemoryState] = {}
    records: List[dict] = []

    # Temporarily swap repo state getter with isolated batch state dictionary
    orig_repo = assistant.repo

    class _BatchRepo:
        def ensure_conversation(self, conversation_id: str, title=None):
            if conversation_id not in conv_states:
                conv_states[conversation_id] = ConversationMemoryState(conversation_id=conversation_id)

        def get_conversation_state(self, conversation_id: str) -> ConversationMemoryState:
            return conv_states.setdefault(conversation_id, ConversationMemoryState(conversation_id=conversation_id))

        def save_turn(self, conversation_id, turn_number, user_text, assistant_payload, state):
            conv_states[conversation_id] = state

    assistant.repo = _BatchRepo()
    try:
        for row in df.itertuples(index=False):
            cid = str(row.conversation_id)
            resp = assistant.process_turn(
                message=str(row.question_text),
                conversation_id=cid,
                persist=True,
            )
            line_obj = {
                "question_id": str(row.question_id),
                "action": resp.action,
                "answer_text": resp.answer_text,
                "cited_product_ids": resp.cited_product_ids,
                "cited_policy_sections": resp.cited_policy_sections,
                "stated_prices": [{"product_id": sp.product_id, "price_inr": sp.price_inr} for sp in resp.stated_prices],
                "stated_facts": [{"product_id": sf.product_id, "field": sf.field, "value": sf.value} for sf in resp.stated_facts],
                "latency_ms": resp.latency_ms,
                "tokens_in": resp.tokens_in,
                "tokens_out": resp.tokens_out,
            }
            records.append(line_obj)
    finally:
        assistant.repo = orig_repo

    # Preserve input order of questions_csv if desired, or write all records cleanly
    by_qid = {r["question_id"]: r for r in records}
    orig_order = pd.read_csv(questions_csv, dtype=str)["question_id"].tolist()
    ordered = [by_qid[qid] for qid in orig_order if qid in by_qid]

    with open(out_jsonl, "w", encoding="utf-8") as f:
        for obj in ordered:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    return ordered
