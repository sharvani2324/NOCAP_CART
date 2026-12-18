"""FastAPI End-to-End Integration Tests across all NOCAP CART endpoints."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app


def test_full_api_integration_flow():
    with TestClient(app) as client:
        # 1. Health & Settings
        h = client.get("/health")
        assert h.status_code == 200
        hdata = h.json()
        assert hdata["status"] == "ok"
        assert hdata["catalogue_loaded"] == 5000
        assert hdata["policy_sections_loaded"] == 30

        st = client.get("/api/settings")
        assert st.status_code == 200
        assert st.json()["catalogue_count"] == 5000

        # 2. Products list, search, facets, detail
        facets = client.get("/api/products/meta/facets")
        assert facets.status_code == 200
        assert len(facets.json()["categories"]) == 10

        search = client.post(
            "/api/products/search",
            json={"sub_category": "Kurtas", "material": "cotton", "max_price": 1500, "sort_by": "price_asc", "limit": 5},
        )
        assert search.status_code == 200
        sdata = search.json()
        assert sdata["total"] >= 1
        pid1 = sdata["items"][0]["product_id"]
        pid2 = sdata["items"][1]["product_id"]

        detail = client.get(f"/api/products/{pid1}")
        assert detail.status_code == 200
        assert detail.json()["product_id"] == pid1

        # 3. Compare endpoint
        cmp_res = client.post("/api/compare", json={"product_ids": [pid1, pid2]})
        assert cmp_res.status_code == 200
        assert len(cmp_res.json()["products"]) == 2

        # 4. Policies endpoints
        pols = client.get("/api/policies")
        assert pols.status_code == 200
        assert len(pols.json()) == 30

        pq = client.post("/api/policies/query", json={"query": "Can I cancel after dispatch?"})
        assert pq.status_code == 200
        assert pq.json()["action"] == "answer"
        assert "5.2" in pq.json()["cited_policy_sections"]

        # 5. Multi-turn chat + conversation persistence
        c_create = client.post("/api/conversations", json={"title": "API Integration Session"})
        assert c_create.status_code == 200
        cid = c_create.json()["conversation_id"]

        turn1 = client.post("/api/chat", json={"conversation_id": cid, "message": "6 mm yoga mat chahiye"})
        assert turn1.status_code == 200
        assert turn1.json()["action"] == "answer"

        turn2 = client.post("/api/chat", json={"conversation_id": cid, "message": "TPE wali 600 ke andar"})
        assert turn2.status_code == 200
        assert turn2.json()["action"] == "answer"
        assert all(p["price_inr"] <= 600 for p in turn2.json()["products"])

        hist = client.get(f"/api/conversations/{cid}")
        assert hist.status_code == 200
        assert len(hist.json()["messages"]) == 4

        # 6. Evaluation run + fetch
        ev_run = client.post("/api/evaluation/run")
        assert ev_run.status_code == 200
        assert ev_run.json()["report"]["primary_score"] >= 0.95

        ev_list = client.get("/api/evaluation")
        assert ev_list.status_code == 200
        assert len(ev_list.json()["runs"]) >= 1
