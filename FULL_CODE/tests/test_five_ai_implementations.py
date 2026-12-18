"""Verification suite for NOCAP CART Five AI Implementations (Sections 2-6 & 10)."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # type: ignore[import-not-found]


def test_five_ai_implementations_end_to_end() -> None:
    with TestClient(app) as client:
        # ---- TEST 1 & 2: NO CAP Verification + Smart Match Explanation ----
        search_res = client.post(
            "/api/products/search",
            json={
                "category": "Home & Kitchen",
                "sub_category": "Curtains",
                "material": "cotton",
                "max_price": 1500,
                "limit": 5,
            },
        )
        assert search_res.status_code == 200
        sdata = search_res.json()
        assert sdata["total"] >= 1
        prod = sdata["items"][0]

        ver = prod["verification"]
        assert ver["label"] == "NO CAP VERIFIED"
        assert ver["verified_count"] + ver["unavailable_count"] == ver["total_count"]
        assert ver["verified_count"] >= 4
        # Every verified check matches real record value
        checks_by_key = {c["key"]: c for c in ver["checks"]}
        assert checks_by_key["product_id"]["value"] == prod["product_id"]
        assert checks_by_key["brand"]["value"] == prod["brand"]
        if prod["rating"] is None:
            assert checks_by_key["rating"]["status"] == "unavailable"

        me = prod["match_explanation"]
        assert me is not None
        reqs = {r["requirement"]: r["detail"] for r in me["matched_reasons"]}
        assert "Category" in reqs and "Home & Kitchen" in reqs["Category"]
        assert "Product Type" in reqs and "Curtains" in reqs["Product Type"]
        assert "Material" in reqs and "cotton" in reqs["Material"].lower()
        assert "Price" in reqs and prod["price_inr"] <= 1500

        # ---- TEST 3: Intelligent Product Comparison + Priority Winner ----
        kettles = client.post(
            "/api/products/search",
            json={"sub_category": "Electric Kettles", "limit": 4},
        ).json()["items"]
        assert len(kettles) >= 2
        cmp_res = client.post(
            "/api/compare",
            json={
                "product_ids": [kettles[0]["product_id"], kettles[1]["product_id"]],
                "priority_query": "Which is better if I want a cheaper product with longer warranty?",
            },
        )
        assert cmp_res.status_code == 200
        cdata = cmp_res.json()
        assert len(cdata["comparison_intelligence"]) >= 1
        assert isinstance(cdata["unverified_specs"], list)
        prec = cdata["priority_recommendation"]
        assert prec is not None
        assert "Lower price" in prec["extracted_priorities"]
        assert len(prec["best_match_product_ids"]) >= 1
        assert all(p["verification"] is not None for p in cdata["products"])

        # ---- TEST 4: Truth Before Purchase Multi-Turn Conversation ----
        c_create = client.post("/api/conversations", json={"title": "Truth Before Purchase Test"}).json()
        cid = c_create["conversation_id"]

        t1 = client.post(
            "/api/chat",
            json={"conversation_id": cid, "message": "Find me wireless headphones under ₹2,000."},
        ).json()
        assert t1["action"] == "answer"
        assert len(t1["products"]) >= 2
        assert all(p["price_inr"] <= 2000 for p in t1["products"])
        assert all(p["verification"] is not None for p in t1["products"])

        t2 = client.post(
            "/api/chat",
            json={"conversation_id": cid, "message": "Which one has active noise cancellation?"},
        ).json()
        assert t2["action"] in ("answer", "refuse")
        assert t2["question_kind"] == "product"
        assert t2["cited_policy_sections"] == []
        # Never falls back to confusing unrelated category; stays on Wireless Earbuds context
        assert "Wireless Earbuds" in (t2["state"]["active_sub_category"] or "")
        if t2["action"] == "answer":
            assert all(
                p["attributes"].get("noise_cancellation") is True for p in t2["products"]
            )

        t3 = client.post(
            "/api/chat",
            json={"conversation_id": cid, "message": "Then which one has the longest battery life?"},
        ).json()
        assert t3["action"] in ("answer", "refuse")
        if t3["action"] == "answer":
            assert "battery" in t3["answer_text"].lower()
            assert len(t3["cited_product_ids"]) == 1
            assert t3["products"][0]["attributes"].get("battery_life_hours") is not None

        # ---- TEST 5: Policy Proof (Verified + Missing Policy Info) ----
        p_ok = client.post(
            "/api/chat",
            json={"message": "Can I return this product?"},
        ).json()
        assert p_ok["action"] == "answer"
        proofs = p_ok["evidence"]["policy_proofs"]
        assert len(proofs) >= 1
        assert proofs[0]["availability_status"] == "Verified in Official Policy"
        assert "Section 1.1" in proofs[0]["source"]

        p_gap = client.post(
            "/api/chat",
            json={"message": "Do you offer Saffron coins or loyalty points?"},
        ).json()
        assert p_gap["action"] == "refuse"
        gap_proofs = p_gap["evidence"]["policy_proofs"]
        assert len(gap_proofs) == 1
        assert gap_proofs[0]["availability_status"] == "Information Not Available"
        assert "Information not available" in gap_proofs[0]["verified_answer"]
