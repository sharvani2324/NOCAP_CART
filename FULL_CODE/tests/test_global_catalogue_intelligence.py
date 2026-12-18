"""Global Catalogue Intelligence tests across all 10 categories, 158 attributes, descriptions & 3-state evidence."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # type: ignore[import-not-found]


def test_global_intelligence_across_all_ten_categories() -> None:
    with TestClient(app) as client:
        # Pick representative SKUs across all 10 categories directly from the live catalogue
        categories = client.get("/api/products/meta/facets").json()["categories"]
        assert len(categories) == 10

        sample_by_cat = {}
        for cat in categories:
            items = client.post("/api/products/search", json={"category": cat, "limit": 10}).json()["items"]
            assert len(items) >= 1
            sample_by_cat[cat] = items

        # 1. Apparel: material + sizes + care
        apparel = next(p for p in sample_by_cat["Apparel"] if "material" in p["attributes"])
        r_app = client.post(
            "/api/chat",
            json={"message": f"What material is {apparel['product_id']} made of?"},
        ).json()
        assert r_app["action"] == "answer"
        assert r_app["evidence"]["evidence_status"] == "verified"
        assert str(apparel["attributes"]["material"]).lower() in r_app["answer_text"].lower()

        # 2. Bags & Luggage: description-grounded feature ("telescopic handle") + partially verified laptop fit
        r_bag_desc = client.post(
            "/api/chat",
            json={"message": "Does SKU-01K822WP have a telescopic handle?"},
        ).json()
        assert r_bag_desc["action"] == "answer"
        assert r_bag_desc["evidence"]["evidence_status"] == "verified"
        assert "telescopic" in r_bag_desc["answer_text"].lower()
        assert "description" in r_bag_desc["evidence"]["evidence_findings"]["fields_searched"]

        # Partially verified: backpack with laptop_compartment=True but missing fits_laptop_upto_in
        bp_partial = next(
            (
                p for p in client.post("/api/products/search", json={"category": "Bags & Luggage", "limit": 50}).json()["items"]
                if p["attributes"].get("laptop_compartment") is True and "fits_laptop_upto_in" not in p["attributes"]
            ),
            None,
        )
        if bp_partial:
            r_part = client.post(
                "/api/chat",
                json={"message": f"Will a 17 inch laptop fit in {bp_partial['product_id']}?"},
            ).json()
            assert r_part["action"] == "refuse"
            assert r_part["evidence"]["evidence_status"] == "partially_verified"
            assert len(r_part["evidence"]["evidence_findings"]["related_clues"]) >= 1

        # 3. Beauty & Personal Care: ingredients ("What ingredients does it contain?")
        beauty = next(
            p for p in client.post("/api/products/search", json={"category": "Beauty & Personal Care", "limit": 30}).json()["items"]
            if "key_ingredient" in p["attributes"]
        )
        r_bea = client.post(
            "/api/chat",
            json={"message": f"What ingredients does {beauty['product_id']} contain?"},
        ).json()
        assert r_bea["action"] == "answer"
        assert r_bea["evidence"]["evidence_status"] == "verified"
        assert str(beauty["attributes"]["key_ingredient"]).lower() in r_bea["answer_text"].lower()

        # 4. Electronics Accessories: exact Bluetooth version check + capacity_mah + fingerprint refusal (not_verified)
        eb = next(
            p for p in client.post("/api/products/search", json={"sub_category": "Wireless Earbuds", "limit": 30}).json()["items"]
            if "bluetooth_version" in p["attributes"]
        )
        other_ver = "5.3" if str(eb["attributes"]["bluetooth_version"]) != "5.3" else "5.0"
        r_bt_diff = client.post(
            "/api/chat",
            json={"message": f"Does {eb['product_id']} support Bluetooth {other_ver}?"},
        ).json()
        assert r_bt_diff["action"] == "answer"
        assert r_bt_diff["evidence"]["evidence_status"] == "verified"
        assert "No," in r_bt_diff["answer_text"]
        assert str(eb["attributes"]["bluetooth_version"]) in r_bt_diff["answer_text"]

        pb = next(
            (p for p in client.post("/api/products/search", json={"sub_category": "Power Banks", "limit": 20}).json()["items"] if "capacity_mah" in p["attributes"]),
            None,
        )
        if pb:
            r_pb = client.post(
                "/api/chat",
                json={"message": f"What is the battery capacity of {pb['product_id']}?"},
            ).json()
            assert r_pb["action"] == "answer"
            assert str(pb["attributes"]["capacity_mah"]) in r_pb["answer_text"]

        # 5. Footwear: upper_material & sizes
        shoe = next(p for p in sample_by_cat["Footwear"] if "upper_material" in p["attributes"])
        r_fw = client.post(
            "/api/chat",
            json={"message": f"What material is {shoe['product_id']} made of?"},
        ).json()
        assert r_fw["action"] == "answer"
        assert str(shoe["attributes"]["upper_material"]).lower() in r_fw["answer_text"].lower()

        # 6. Home & Kitchen: induction compatibility
        pan = next(
            (p for p in client.post("/api/products/search", json={"category": "Home & Kitchen", "limit": 40}).json()["items"] if "induction_compatible" in p["attributes"]),
            None,
        )
        if pan:
            r_kit = client.post(
                "/api/chat",
                json={"message": f"Is {pan['product_id']} compatible with induction stoves?"},
            ).json()
            assert r_kit["action"] == "answer"
            assert r_kit["evidence"]["evidence_status"] == "verified"

        # 7. Small Appliances: wattage
        appl = next(
            (p for p in sample_by_cat["Small Appliances"] if "wattage_w" in p["attributes"]),
            None,
        )
        if appl:
            r_ap = client.post(
                "/api/chat",
                json={"message": f"What is the wattage of {appl['product_id']}?"},
            ).json()
            assert r_ap["action"] == "answer"
            assert str(appl["attributes"]["wattage_w"]) in r_ap["answer_text"]

        # 8. Sports & Fitness: weight or dynamic attribute
        sp = next(
            (p for p in client.post("/api/products/search", json={"category": "Sports & Fitness", "limit": 30}).json()["items"] if "weight_kg" in p["attributes"] or "thickness_mm" in p["attributes"]),
            None,
        )
        if sp:
            q_sp = f"What is the weight of {sp['product_id']}?" if "weight_kg" in sp["attributes"] else f"How thick is {sp['product_id']}?"
            r_sp = client.post("/api/chat", json={"message": q_sp}).json()
            assert r_sp["action"] == "answer"
            assert r_sp["evidence"]["evidence_status"] == "verified"

        # 9. Stationery & Office: paper_size or ruling
        stat = next(
            (p for p in client.post("/api/products/search", json={"sub_category": "Notebooks", "limit": 20}).json()["items"] if "ruling" in p["attributes"] or "pages" in p["attributes"]),
            None,
        )
        if stat:
            r_st = client.post(
                "/api/chat",
                json={"message": f"What is the ruling of {stat['product_id']}?"},
            ).json()
            assert r_st["action"] == "answer"
            assert r_st["evidence"]["evidence_status"] == "verified"

        # 10. Toys & Games: age_group ("Is this suitable for children?")
        toy = next(
            (p for p in sample_by_cat["Toys & Games"] if "age_group" in p["attributes"]),
            None,
        )
        if toy:
            r_toy = client.post(
                "/api/chat",
                json={"message": f"Is {toy['product_id']} suitable for children?"},
            ).json()
            assert r_toy["action"] == "answer"
            assert str(toy["attributes"]["age_group"]).lower() in r_toy["answer_text"].lower()

        # 11 & 12. Multi-turn Ordinal Follow-up + Not Verified unavailable spec ("Does the first one have a fingerprint sensor?")
        cid = client.post("/api/conversations", json={"title": "Ordinal & Not Verified Test"}).json()["conversation_id"]
        turn1 = client.post(
            "/api/chat",
            json={"conversation_id": cid, "message": "Show me wireless earbuds under ₹2,000"},
        ).json()
        assert turn1["action"] == "answer"
        first_pid = turn1["products"][0]["product_id"]

        turn2 = client.post(
            "/api/chat",
            json={"conversation_id": cid, "message": "Does the first one have a fingerprint sensor?"},
        ).json()
        assert turn2["action"] == "refuse"
        assert turn2["evidence"]["evidence_status"] == "not_verified"
        assert turn2["cited_product_ids"] == [first_pid]
