"""Persistent Repository supporting Supabase PostgreSQL & honest local dev fallback."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.conversation.memory import ConversationMemoryState
from app.database.connection import DatabaseManager


class BaseRepository:
    def load_all_products(self) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def load_all_policies(self) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def ensure_conversation(self, conversation_id: str, title: Optional[str] = None) -> None:
        raise NotImplementedError

    def list_conversations(self, limit: int = 30) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def get_conversation_detail(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        raise NotImplementedError

    def get_conversation_state(self, conversation_id: str) -> ConversationMemoryState:
        raise NotImplementedError

    def save_turn(
        self,
        conversation_id: str,
        turn_number: int,
        user_text: str,
        assistant_payload: Dict[str, Any],
        state: ConversationMemoryState,
    ) -> None:
        raise NotImplementedError

    def save_comparison(self, comparison: Dict[str, Any], conversation_id: Optional[str]) -> None:
        raise NotImplementedError

    def save_evaluation_run(self, run_id: str, model_mode: str, report: Dict[str, Any], details: List[Dict[str, Any]]) -> None:
        raise NotImplementedError

    def list_evaluation_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def get_evaluation_run_detail(self, run_id: str) -> Optional[Dict[str, Any]]:
        raise NotImplementedError


class PostgresRepository(BaseRepository):
    """Real Supabase PostgreSQL persistence."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def load_all_products(self) -> List[Dict[str, Any]]:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT product_id, title, brand, category, sub_category, description,
                           price_inr, mrp_inr, stock_status, rating, review_count,
                           attributes, retailer_url
                    FROM products
                    ORDER BY product_id;
                    """
                )
                return list(cur.fetchall())

    def load_all_policies(self) -> List[Dict[str, Any]]:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT section_id, parent_section_id, section_name, subsection_name,
                           content, source_reference
                    FROM policy_sections
                    ORDER BY section_id;
                    """
                )
                return list(cur.fetchall())

    def ensure_conversation(self, conversation_id: str, title: Optional[str] = None) -> None:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO conversations (conversation_id, title)
                    VALUES (%s, %s)
                    ON CONFLICT (conversation_id) DO UPDATE SET updated_at = NOW();
                    """,
                    (conversation_id, title),
                )
                cur.execute(
                    """
                    INSERT INTO conversation_state (conversation_id)
                    VALUES (%s)
                    ON CONFLICT (conversation_id) DO NOTHING;
                    """,
                    (conversation_id,),
                )
                conn.commit()

    def list_conversations(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT c.conversation_id, c.title, c.created_at, c.updated_at,
                           COUNT(m.id) AS message_count
                    FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.conversation_id
                    GROUP BY c.conversation_id, c.title, c.created_at, c.updated_at
                    ORDER BY c.updated_at DESC
                    LIMIT %s;
                    """,
                    (limit,),
                )
                rows = []
                for r in cur.fetchall():
                    rows.append(
                        {
                            "conversation_id": r["conversation_id"],
                            "title": r["title"] or r["conversation_id"],
                            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
                            "message_count": int(r["message_count"]),
                        }
                    )
                return rows

    def get_conversation_detail(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM conversations WHERE conversation_id = %s;", (conversation_id,))
                conv = cur.fetchone()
                if not conv:
                    return None
                cur.execute(
                    """
                    SELECT id, turn_number, role, message_text, action, cited_product_ids,
                           cited_policy_sections, stated_prices, stated_facts, evidence,
                           clarification_options, latency_ms, tokens_in, tokens_out, created_at
                    FROM messages
                    WHERE conversation_id = %s
                    ORDER BY id ASC;
                    """,
                    (conversation_id,),
                )
                msgs = []
                for m in cur.fetchall():
                    m_dict = dict(m)
                    m_dict["created_at"] = m["created_at"].isoformat() if m["created_at"] else None
                    if m_dict["latency_ms"] is not None:
                        m_dict["latency_ms"] = float(m_dict["latency_ms"])
                    msgs.append(m_dict)
                state = self.get_conversation_state(conversation_id)
                return {
                    "conversation_id": conv["conversation_id"],
                    "title": conv["title"] or conv["conversation_id"],
                    "created_at": conv["created_at"].isoformat() if conv["created_at"] else None,
                    "messages": msgs,
                    "state": state.to_dict(),
                }

    def get_conversation_state(self, conversation_id: str) -> ConversationMemoryState:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM conversation_state WHERE conversation_id = %s;", (conversation_id,))
                st = cur.fetchone()
                cur.execute(
                    "SELECT message_text FROM messages WHERE conversation_id = %s AND role = 'user' ORDER BY id ASC;",
                    (conversation_id,),
                )
                hist = [r["message_text"] for r in cur.fetchall()]
                if not st:
                    return ConversationMemoryState(conversation_id=conversation_id, history_texts=hist)
                return ConversationMemoryState(
                    conversation_id=conversation_id,
                    turn_count=len(hist),
                    active_category=st["active_category"],
                    active_sub_category=st["active_sub_category"],
                    active_brand=st["active_brand"],
                    budget_max=st["budget_max"],
                    budget_min=st["budget_min"],
                    required_attributes=st["required_attributes"] or {},
                    optional_preferences=st["optional_preferences"] or {},
                    selected_product_id=st["selected_product_id"],
                    clarification_state=st["clarification_state"] or {},
                    active_product_ids=st["active_product_ids"] or [],
                    active_comparison_ids=st["active_comparison_ids"] or [],
                    history_texts=hist,
                )

    def save_turn(
        self,
        conversation_id: str,
        turn_number: int,
        user_text: str,
        assistant_payload: Dict[str, Any],
        state: ConversationMemoryState,
    ) -> None:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO messages (conversation_id, turn_number, role, message_text)
                    VALUES (%s, %s, 'user', %s);
                    """,
                    (conversation_id, turn_number, user_text),
                )
                cur.execute(
                    """
                    INSERT INTO messages (
                        conversation_id, turn_number, role, message_text, action,
                        cited_product_ids, cited_policy_sections, stated_prices,
                        stated_facts, evidence, clarification_options,
                        latency_ms, tokens_in, tokens_out
                    ) VALUES (
                        %s, %s, 'assistant', %s, %s,
                        %s::jsonb, %s::jsonb, %s::jsonb,
                        %s::jsonb, %s::jsonb, %s::jsonb,
                        %s, %s, %s
                    );
                    """,
                    (
                        conversation_id,
                        turn_number,
                        assistant_payload["message_text"],
                        assistant_payload["action"],
                        json.dumps(assistant_payload["cited_product_ids"]),
                        json.dumps(assistant_payload["cited_policy_sections"]),
                        json.dumps(assistant_payload["stated_prices"]),
                        json.dumps(assistant_payload["stated_facts"]),
                        json.dumps(assistant_payload["evidence"]),
                        json.dumps(assistant_payload["clarification_options"]),
                        assistant_payload["latency_ms"],
                        assistant_payload["tokens_in"],
                        assistant_payload["tokens_out"],
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO conversation_state (
                        conversation_id, active_category, active_sub_category, active_brand,
                        budget_max, budget_min, required_attributes, optional_preferences,
                        selected_product_id, clarification_state, active_product_ids,
                        active_comparison_ids, updated_at
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s::jsonb, %s::jsonb, %s::jsonb, NOW()
                    )
                    ON CONFLICT (conversation_id) DO UPDATE SET
                        active_category = EXCLUDED.active_category,
                        active_sub_category = EXCLUDED.active_sub_category,
                        active_brand = EXCLUDED.active_brand,
                        budget_max = EXCLUDED.budget_max,
                        budget_min = EXCLUDED.budget_min,
                        required_attributes = EXCLUDED.required_attributes,
                        optional_preferences = EXCLUDED.optional_preferences,
                        selected_product_id = EXCLUDED.selected_product_id,
                        clarification_state = EXCLUDED.clarification_state,
                        active_product_ids = EXCLUDED.active_product_ids,
                        active_comparison_ids = EXCLUDED.active_comparison_ids,
                        updated_at = NOW();
                    """,
                    (
                        conversation_id,
                        state.active_category,
                        state.active_sub_category,
                        state.active_brand,
                        state.budget_max,
                        state.budget_min,
                        json.dumps(state.required_attributes),
                        json.dumps(state.optional_preferences),
                        state.selected_product_id,
                        json.dumps(state.clarification_state),
                        json.dumps(state.active_product_ids),
                        json.dumps(state.active_comparison_ids),
                    ),
                )
                cur.execute("UPDATE conversations SET updated_at = NOW() WHERE conversation_id = %s;", (conversation_id,))
                conn.commit()

    def save_comparison(self, comparison: Dict[str, Any], conversation_id: Optional[str]) -> None:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                if conversation_id:
                    self.ensure_conversation(conversation_id)
                cur.execute(
                    """
                    INSERT INTO comparisons (comparison_id, conversation_id, product_ids, comparison_data)
                    VALUES (%s, %s, %s::jsonb, %s::jsonb)
                    ON CONFLICT (comparison_id) DO NOTHING;
                    """,
                    (
                        comparison["comparison_id"],
                        conversation_id,
                        json.dumps([p["product_id"] for p in comparison["products"]]),
                        json.dumps(comparison),
                    ),
                )
                conn.commit()

    def save_evaluation_run(self, run_id: str, model_mode: str, report: Dict[str, Any], details: List[Dict[str, Any]]) -> None:
        c = report.get("components", {})
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO evaluation_runs (
                        run_id, dataset_split, model_mode, primary_score, action_accuracy,
                        grounded_rate, mean_helpfulness, hallucinated_prices_total,
                        refusal_metrics, clarify_metrics, answer_metrics, confusion_matrix,
                        score_by_question_type, latency_stats, token_stats, n_questions, full_report
                    ) VALUES (
                        %s, 'dev', %s, %s, %s, %s, %s, %s,
                        %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb,
                        %s::jsonb, %s::jsonb, %s::jsonb, %s, %s::jsonb
                    );
                    """,
                    (
                        run_id,
                        model_mode,
                        report["primary_score"],
                        c.get("action_accuracy", 0.0),
                        c.get("grounded_rate_when_action_correct", 0.0),
                        c.get("mean_helpfulness_when_action_correct", 0.0),
                        c.get("hallucinated_prices_total", 0),
                        json.dumps(c.get("refusal", {})),
                        json.dumps(c.get("clarify", {})),
                        json.dumps(c.get("answer", {})),
                        json.dumps(report.get("confusion_expected_vs_predicted", {})),
                        json.dumps(report.get("score_by_question_type", {})),
                        json.dumps(report.get("latency_ms", {})),
                        json.dumps(report.get("tokens", {})),
                        report.get("n_truth_questions", 0),
                        json.dumps(report),
                    ),
                )
                for d in details:
                    cur.execute(
                        """
                        INSERT INTO evaluation_results (
                            run_id, question_id, question_text, expected_action,
                            predicted_action, question_type, action_correct, grounded,
                            helpful, hallucinated_prices, score, latency_ms, issues, prediction_payload
                        ) VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb
                        );
                        """,
                        (
                            run_id,
                            d["question_id"],
                            d.get("question_text", ""),
                            d["expected_action"],
                            d.get("predicted_action"),
                            d.get("question_type", ""),
                            d.get("action_correct", 0.0),
                            d.get("grounded", 0),
                            d.get("helpful", 0.0),
                            d.get("hallucinated_prices", 0),
                            d.get("score", 0.0),
                            d.get("latency_ms", 0.0),
                            json.dumps(d.get("issues", [])),
                            json.dumps(d.get("prediction", {})),
                        ),
                    )
                conn.commit()

    def list_evaluation_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT run_id, dataset_split, model_mode, primary_score, action_accuracy,
                           grounded_rate, mean_helpfulness, hallucinated_prices_total,
                           refusal_metrics, clarify_metrics, answer_metrics, confusion_matrix,
                           score_by_question_type, latency_stats, token_stats, n_questions, created_at
                    FROM evaluation_runs
                    ORDER BY created_at DESC
                    LIMIT %s;
                    """,
                    (limit,),
                )
                out = []
                for r in cur.fetchall():
                    d = dict(r)
                    d["primary_score"] = float(d["primary_score"])
                    d["action_accuracy"] = float(d["action_accuracy"])
                    d["grounded_rate"] = float(d["grounded_rate"])
                    d["mean_helpfulness"] = float(d["mean_helpfulness"])
                    d["created_at"] = r["created_at"].isoformat() if r["created_at"] else None
                    out.append(d)
                return out

    def get_evaluation_run_detail(self, run_id: str) -> Optional[Dict[str, Any]]:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM evaluation_runs WHERE run_id = %s;", (run_id,))
                run = cur.fetchone()
                if not run:
                    return None
                cur.execute("SELECT * FROM evaluation_results WHERE run_id = %s ORDER BY id ASC;", (run_id,))
                details = [dict(x) for x in cur.fetchall()]
                for d in details:
                    d["action_correct"] = float(d["action_correct"])
                    d["helpful"] = float(d["helpful"])
                    d["score"] = float(d["score"])
                    d["latency_ms"] = float(d["latency_ms"])
                    d["created_at"] = d["created_at"].isoformat() if d["created_at"] else None
                res = dict(run)
                res["primary_score"] = float(res["primary_score"])
                res["action_accuracy"] = float(res["action_accuracy"])
                res["grounded_rate"] = float(res["grounded_rate"])
                res["mean_helpfulness"] = float(res["mean_helpfulness"])
                res["created_at"] = res["created_at"].isoformat() if res["created_at"] else None
                res["details"] = details
                return res


class LocalMemoryRepository(BaseRepository):
    """In-memory dev fallback when Supabase DATABASE_URL is not yet configured."""

    def __init__(self) -> None:
        self.conversations: Dict[str, Dict[str, Any]] = {}
        self.messages: Dict[str, List[Dict[str, Any]]] = {}
        self.states: Dict[str, ConversationMemoryState] = {}
        self.comparisons: List[Dict[str, Any]] = []
        self.eval_runs: List[Dict[str, Any]] = []
        self.eval_details: Dict[str, List[Dict[str, Any]]] = {}

    def load_all_products(self) -> List[Dict[str, Any]]:
        return []

    def load_all_policies(self) -> List[Dict[str, Any]]:
        return []

    def ensure_conversation(self, conversation_id: str, title: Optional[str] = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        if conversation_id not in self.conversations:
            self.conversations[conversation_id] = {
                "conversation_id": conversation_id,
                "title": title or conversation_id,
                "created_at": now,
                "updated_at": now,
            }
            self.messages[conversation_id] = []
            self.states[conversation_id] = ConversationMemoryState(conversation_id=conversation_id)
        else:
            self.conversations[conversation_id]["updated_at"] = now

    def list_conversations(self, limit: int = 30) -> List[Dict[str, Any]]:
        items = []
        for cid, c in self.conversations.items():
            items.append(
                {
                    **c,
                    "message_count": len(self.messages.get(cid, [])),
                }
            )
        items.sort(key=lambda x: x["updated_at"] or "", reverse=True)
        return items[:limit]

    def get_conversation_detail(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        conv = self.conversations.get(conversation_id)
        if not conv:
            return None
        return {
            **conv,
            "messages": self.messages.get(conversation_id, []),
            "state": self.get_conversation_state(conversation_id).to_dict(),
        }

    def get_conversation_state(self, conversation_id: str) -> ConversationMemoryState:
        if conversation_id not in self.states:
            self.states[conversation_id] = ConversationMemoryState(conversation_id=conversation_id)
        return self.states[conversation_id]

    def save_turn(
        self,
        conversation_id: str,
        turn_number: int,
        user_text: str,
        assistant_payload: Dict[str, Any],
        state: ConversationMemoryState,
    ) -> None:
        self.ensure_conversation(conversation_id, title=user_text[:80])
        now = datetime.now(timezone.utc).isoformat()
        self.messages[conversation_id].append(
            {
                "turn_number": turn_number,
                "role": "user",
                "message_text": user_text,
                "created_at": now,
            }
        )
        self.messages[conversation_id].append(
            {
                "turn_number": turn_number,
                "role": "assistant",
                **assistant_payload,
                "created_at": now,
            }
        )
        self.states[conversation_id] = state

    def save_comparison(self, comparison: Dict[str, Any], conversation_id: Optional[str]) -> None:
        self.comparisons.append(comparison)

    def save_evaluation_run(self, run_id: str, model_mode: str, report: Dict[str, Any], details: List[Dict[str, Any]]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        c = report.get("components", {})
        rec = {
            "run_id": run_id,
            "dataset_split": "dev",
            "model_mode": model_mode,
            "primary_score": report["primary_score"],
            "action_accuracy": c.get("action_accuracy", 0.0),
            "grounded_rate": c.get("grounded_rate_when_action_correct", 0.0),
            "mean_helpfulness": c.get("mean_helpfulness_when_action_correct", 0.0),
            "hallucinated_prices_total": c.get("hallucinated_prices_total", 0),
            "refusal_metrics": c.get("refusal", {}),
            "clarify_metrics": c.get("clarify", {}),
            "answer_metrics": c.get("answer", {}),
            "confusion_matrix": report.get("confusion_expected_vs_predicted", {}),
            "score_by_question_type": report.get("score_by_question_type", {}),
            "latency_stats": report.get("latency_ms", {}),
            "token_stats": report.get("tokens", {}),
            "n_questions": report.get("n_truth_questions", 0),
            "full_report": report,
            "created_at": now,
        }
        self.eval_runs.insert(0, rec)
        self.eval_details[run_id] = details

    def list_evaluation_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        return self.eval_runs[:limit]

    def get_evaluation_run_detail(self, run_id: str) -> Optional[Dict[str, Any]]:
        for r in self.eval_runs:
            if r["run_id"] == run_id:
                return {**r, "details": self.eval_details.get(run_id, [])}
        return None
