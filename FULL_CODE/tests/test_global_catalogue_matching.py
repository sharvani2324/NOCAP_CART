"""Global Catalogue Matching Tests across all categories (exact, typo, variant, ambiguous, absent)."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # type: ignore[import-not-found]


def test_global_catalogue_matching_and_honest_unavailability() -> None:
    with TestClient(app) as client:
        # 1. Existing exact product across categories (Small Appliances, Electronics, Apparel, Bags)
        r_exact = client.post("/api/chat", json={"message": "Zentrix DriftEdge 900 white mouse price"}).json()
        assert r_exact["action"] == "answer"
        assert r_exact["cited_product_ids"] == ["SKU-5TNRREE0"]
        assert r_exact["stated_prices"][0]["price_inr"] == 719

        r_bag = client.post("/api/chat", json={"message": "show me brown leather wallet"}).json()
        assert r_bag["action"] == "answer"
        assert len(r_bag["products"]) >= 1
        assert all(p["sub_category"] == "Wallets" and str(p["attributes"].get("colour")).lower() == "brown" for p in r_bag["products"])

        # 2. Existing product with spelling mistake
        r_typo = client.post("/api/chat", json={"message": "kitchora glidsoft airfryer"}).json()
        assert r_typo["action"] in ("answer", "clarify")
        assert len(r_typo["cited_product_ids"]) >= 1
        assert all(p["sub_category"] == "Air Fryers" and p["brand"] == "Kitchora" for p in r_typo["products"])

        r_typo2 = client.post("/api/chat", json={"message": "krida ion flex football rate?"}).json()
        assert r_typo2["action"] == "clarify"
        assert set(r_typo2["cited_product_ids"]) == {"SKU-82SDAU5J", "SKU-E8U68RNR"}

        # 3. Existing product with a specific variant
        r_var = client.post("/api/chat", json={"message": "Zentrix DriftEdge 900 blue mouse bluetooth hai?"}).json()
        assert r_var["action"] == "answer"
        assert r_var["cited_product_ids"] == ["SKU-4QFP37VI"]

        # 4. Ambiguous query clarifies matching variants only
        r_amb = client.post("/api/chat", json={"message": "Sanchayo NimbusMax steel container set stock me hai?"}).json()
        assert r_amb["action"] == "clarify"
        assert set(r_amb["cited_product_ids"]) == {"SKU-MWGEAUCR", "SKU-SEU9NIIX"}

        # 5. Product in existing category where requested item/brand does NOT exist -> refuse cleanly, no unrelated fallbacks
        for q_absent in (
            "Fossil leather wallet",
            "wireless webcam",
            "ceramic dinnerware vase",
            "microwave oven",
            "coffee maker",
            "dining table",
        ):
            r_abs = client.post("/api/chat", json={"message": q_absent}).json()
            assert r_abs["action"] == "refuse", f"{q_absent!r} unexpectedly returned {r_abs['action']}: {r_abs['answer_text']}"
            assert r_abs["products"] == []
            assert r_abs["cited_product_ids"] == []
            assert "not available in our catalogue" in r_abs["answer_text"].lower()

        # 6. Completely unavailable brands / unrelated categories -> refuse cleanly
        for q_ext in ("Philips air fryer", "wooden office chair", "washing machine", "umbrella", "gaming console"):
            r_ext = client.post("/api/chat", json={"message": q_ext}).json()
            assert r_ext["action"] == "refuse", f"{q_ext!r} returned {r_ext['action']}"
            assert r_ext["products"] == []
            assert r_ext["cited_product_ids"] == []

        # 7. Discovery /api/products/search text search also rejects absent items instead of noise
        for q_disc_miss in ("Fossil leather wallet", "coffee maker", "dining table", "ceramic dinnerware vase"):
            d_miss = client.post("/api/products/search", json={"query": q_disc_miss, "limit": 10}).json()
            assert d_miss["total"] == 0, f"Discovery returned {d_miss['total']} noise hits for {q_disc_miss!r}"
            assert d_miss["items"] == []

        d_hit = client.post("/api/products/search", json={"query": "cotton curtains", "limit": 10}).json()
        assert d_hit["total"] >= 1
        assert all(p["sub_category"] == "Curtains" for p in d_hit["items"])
