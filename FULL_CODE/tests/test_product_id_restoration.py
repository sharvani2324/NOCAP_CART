"""End-to-end verification for consistent product_id restoration across NOCAP CART."""
from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # type: ignore[import-not-found]
from app.retrieval.catalogue_loader import CatalogueIndex  # type: ignore[import-not-found]
from app.retrieval.product_search import ProductSearchEngine  # type: ignore[import-not-found]
from app.verification.comparator import ProductComparator  # type: ignore[import-not-found]
from app.verification.trust_explainer import build_verification_summary  # type: ignore[import-not-found]

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "R3_Grounded_Shopping_Assistant" / "data"


def test_original_catalogue_product_ids_preserved_across_apis() -> None:
    """1-5. Discovery, Detail, Ask, Evidence Citations, and Compare preserve exact RT-03 product_id values."""
    with open(DATA_DIR / "catalogue.csv", encoding="utf-8", newline="") as f:
        csv_rows = {row["product_id"].strip(): row for row in csv.DictReader(f)}
    assert len(csv_rows) == 5000

    with TestClient(app) as client:
        # 1. Product Discovery search & exact SKU lookup
        sample_pid = "SKU-Q5D8RXEY"
        expected_row = csv_rows[sample_pid]

        disc_res = client.post("/api/products/search", json={"query": sample_pid, "limit": 5})
        assert disc_res.status_code == 200
        items = disc_res.json()["items"]
        assert len(items) >= 1
        assert items[0]["product_id"] == sample_pid
        assert items[0]["title"] == expected_row["title"].strip()
        assert items[0]["price_inr"] == int(expected_row["price_inr"])
        checks_by_key = {c["key"]: c for c in items[0]["verification"]["checks"]}
        assert checks_by_key["product_id"]["status"] == "verified"
        assert checks_by_key["product_id"]["value"] == sample_pid

        # 2. Product Detail endpoint retains exact product_id
        det_res = client.get(f"/api/products/{sample_pid}")
        assert det_res.status_code == 200
        assert det_res.json()["product_id"] == sample_pid

        # 3 & 4. Ask flow + multi-turn follow-up + evidence citations
        ask_res = client.post(
            "/api/chat",
            json={
                "message": f"Tell me verified price, stock and specs for {expected_row['title']} ({sample_pid})",
                "selected_product_id": sample_pid,
                "reset_context": True,
            },
        )
        assert ask_res.status_code == 200
        adata = ask_res.json()
        cid = adata["conversation_id"]
        assert adata["action"] == "answer"
        assert sample_pid in adata["answer_text"]
        assert adata["cited_product_ids"] == [sample_pid]
        assert adata["state"]["selected_product_id"] == sample_pid
        assert adata["products"][0]["product_id"] == sample_pid
        assert adata["evidence"]["cited_products"][0]["product_id"] == sample_pid
        assert all(sf["product_id"] == sample_pid for sf in adata["stated_facts"])
        assert all(sp["product_id"] == sample_pid for sp in adata["stated_prices"])

        # Follow-up question preserves exact product_id and does not cite other products
        fu_spec = client.post(
            "/api/chat",
            json={"conversation_id": cid, "message": "What material is this made of?"},
        )
        assert fu_spec.status_code == 200
        f1 = fu_spec.json()
        assert f1["action"] == "answer"
        assert f1["cited_product_ids"] == [sample_pid]
        assert f1["state"]["selected_product_id"] == sample_pid
        assert f1["evidence"]["evidence_findings"]["product_id"] == sample_pid

        fu_policy = client.post(
            "/api/chat",
            json={"conversation_id": cid, "message": "Can I return this?"},
        )
        assert fu_policy.status_code == 200
        f2 = fu_policy.json()
        assert f2["action"] == "answer"
        assert f2["question_kind"] == "mixed"
        assert f2["cited_product_ids"] == [sample_pid]
        assert f2["state"]["selected_product_id"] == sample_pid


def test_compare_distinguishes_identical_or_similar_title_variants_by_product_id() -> None:
    """6. Compare retains product_ids and distinguishes identical/near-identical titles."""
    cat = CatalogueIndex.from_csv(DATA_DIR / "catalogue.csv")

    by_title: dict[str, list[dict]] = defaultdict(list)
    for p in cat.products:
        by_title[p["title"]].append(p)

    dup_group = next((grp for grp in by_title.values() if len(grp) >= 2), None)
    assert dup_group is not None, "Expected at least one pair of identical-title variants in RT-03 catalogue"

    p1, p2 = dup_group[0], dup_group[1]
    assert p1["product_id"] != p2["product_id"]
    assert p1["title"] == p2["title"]

    comp = ProductComparator(cat)
    res = comp.compare([p1["product_id"], p2["product_id"]])

    assert [p.product_id for p in res.products] == [p1["product_id"], p2["product_id"]]
    pid_rows = [r for r in res.rows if r.field == "product_id"]
    assert len(pid_rows) == 1
    assert pid_rows[0].values[p1["product_id"]] == p1["product_id"]
    assert pid_rows[0].values[p2["product_id"]] == p2["product_id"]
    assert pid_rows[0].values_differ is True

    # Any per-product intelligence or unverified note must include product_id when distinguishing variants
    combined_notes = " ".join(res.comparison_intelligence + [u["note"] for u in res.unverified_specs])
    if p1["price_inr"] != p2["price_inr"]:
        assert p1["product_id"] in combined_notes or p2["product_id"] in combined_notes


def test_missing_product_id_not_fabricated() -> None:
    """7. Genuinely missing product_id stays None/unavailable without inventing replacements."""
    synthetic_missing = [
        {
            "product_id": None,
            "title": "Unidentified Cotton Towel",
            "brand": "TestMill",
            "category": "Home & Kitchen",
            "sub_category": "Bath Towels",
            "description": "Soft towel without SKU in test input.",
            "price_inr": 499,
            "mrp_inr": 699,
            "discount_inr": 200,
            "stock_status": "in_stock",
            "rating": None,
            "review_count": 0,
            "attributes": {"material": "cotton"},
            "retailer_url": None,
        },
        {
            "product_id": "",
            "title": "Second Unidentified Cotton Towel",
            "brand": "TestMill",
            "category": "Home & Kitchen",
            "sub_category": "Bath Towels",
            "description": "Another test record with empty product_id.",
            "price_inr": 599,
            "mrp_inr": 799,
            "discount_inr": 200,
            "stock_status": "in_stock",
            "rating": None,
            "review_count": 0,
            "attributes": {"material": "cotton"},
            "retailer_url": None,
        },
    ]

    cat = CatalogueIndex(synthetic_missing, source_name="test:missing_pid")
    assert cat.by_id == {}

    engine = ProductSearchEngine(cat)
    total, items, _ = engine.browse_with_facets(query="cotton towel")
    assert total == 2
    out = [CatalogueIndex.to_product_out(p, verification=build_verification_summary(p)) for p in items]
    assert all(item.product_id is None for item in out)
    for item in out:
        pid_chk = next(c for c in item.verification["checks"] if c["key"] == "product_id")
        assert pid_chk["status"] == "unavailable"
        assert pid_chk["value"] is None
