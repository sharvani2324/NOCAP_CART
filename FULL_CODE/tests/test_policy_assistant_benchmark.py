"""Verification suite for all 18 Store Policy benchmark cases, paraphrases, multi-section, mixed, and diagnostics."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # type: ignore[import-not-found]


def test_all_18_benchmark_policy_questions_and_multi_section_mixed() -> None:
    cases = [
        ("What is the return period?", "answer", ["1.1"]),
        ("Are returns free?", "answer", ["1.2"]),
        ("What condition should returned products be in?", "answer", ["1.3"]),
        ("How long do refunds take?", "answer", ["1.5"]),
        ("Is delivery free?", "answer", ["2.1"]),
        ("How many days does delivery take?", "answer", ["2.2"]),
        ("Do you deliver outside India?", "answer", ["2.3"]),
        ("What does low stock mean?", "answer", ["2.5"]),
        ("Does every product have a warranty?", "answer", ["3.1"]),
        ("What payment methods are accepted?", "answer", ["4.1"]),
        ("What is the COD limit?", "answer", ["4.2"]),
        ("Can I cancel after dispatch?", "answer", ["5.2"]),
        ("Can I return opened perfume?", "answer", ["6.1"]),
        ("Can I return used earbuds?", "answer", ["6.2"]),
        ("Can I use two coupons together?", "answer", ["7.3"]),
        ("Do you offer price matching?", "answer", ["7.4"]),
        ("How can I contact support?", "answer", ["8.1"]),
        ("Do you offer EMI?", "refuse", []),
    ]

    with TestClient(app) as client:
        # 1. All 18 required benchmark cases
        for question, expected_action, expected_sections in cases:
            res = client.post("/api/chat", json={"message": question})
            assert res.status_code == 200
            data = res.json()
            assert data["action"] == expected_action, f"{question!r}: got {data['action']} ({data['answer_text']})"
            assert data["question_kind"] == "policy", f"{question!r}: got kind={data['question_kind']}"
            assert data["cited_product_ids"] == [], f"{question!r}: unexpectedly cited products {data['cited_product_ids']}"
            for sec in expected_sections:
                assert sec in data["cited_policy_sections"], (
                    f"{question!r}: expected {sec} in {data['cited_policy_sections']}"
                )

        # 2. Paraphrases, multi-section & unsupported questions
        multi = client.post("/api/chat", json={"message": "Can I return opened shampoo if it arrived damaged?"}).json()
        assert multi["action"] == "answer"
        assert "6.1" in multi["cited_policy_sections"]
        assert "1.7" in multi["cited_policy_sections"]

        para_fail = client.post("/api/chat", json={"message": "What if money got deducted but order failed?"}).json()
        assert para_fail["action"] == "answer"
        assert "4.3" in para_fail["cited_policy_sections"]

        para_60 = client.post("/api/chat", json={"message": "Can I return a product after 60 days?"}).json()
        assert para_60["action"] == "answer"
        assert "1.1" in para_60["cited_policy_sections"]
        assert "30 days" in para_60["answer_text"]

        gift_gap = client.post("/api/chat", json={"message": "Do you offer gift wrapping?"}).json()
        assert gift_gap["action"] == "refuse"
        assert gift_gap["cited_policy_sections"] == []

        # 3. Mixed product + policy question cites both catalogue products and policy section
        mixed = client.post(
            "/api/chat",
            json={"message": "What is the price of cotton kurtas and can I return them?"},
        ).json()
        assert mixed["action"] == "answer"
        assert mixed["question_kind"] == "mixed"
        assert len(mixed["cited_product_ids"]) >= 1
        assert "1.1" in mixed["cited_policy_sections"]

        # 4. Diagnostics accurately report policy availability and indexed subsections
        h = client.get("/health").json()
        assert h["policy_sections_loaded"] == 30
        assert h["retrieval"]["policy"]["status"] == "Operational"
        assert h["retrieval"]["policy"]["available"] is True
        assert h["retrieval"]["policy"]["subsections_count"] == 30

        st = client.get("/api/settings").json()
        assert st["policy_subsections_count"] == 30
        assert st["retrieval"]["policy"]["status"] == "Operational"
