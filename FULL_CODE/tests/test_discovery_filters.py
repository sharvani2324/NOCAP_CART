"""Exhaustive verification of Start Shopping / Product Discovery dynamic filters against official catalogue.csv."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # type: ignore[import-not-found]


def _load_source_rows() -> list[dict[str, Any]]:
    csv_path = (
        Path(__file__).resolve().parent.parent.parent
        / "R3_Grounded_Shopping_Assistant"
        / "data"
        / "catalogue.csv"
    )
    parsed: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            parsed.append(
                {
                    "product_id": r["product_id"].strip(),
                    "brand": r["brand"].strip(),
                    "category": r["category"].strip(),
                    "sub_category": r["sub_category"].strip(),
                    "price_int": int(r["price_inr"]),
                    "attrs": json.loads(r["attributes"]) if r.get("attributes") else {},
                }
            )
    return parsed


def test_discovery_filters_against_complete_catalogue() -> None:
    src = _load_source_rows()
    assert len(src) == 5000

    src_brands = sorted({r["brand"] for r in src if r["brand"]}, key=str.lower)
    src_categories = sorted({r["category"] for r in src if r["category"]}, key=str.lower)
    src_subcats = sorted({r["sub_category"] for r in src if r["sub_category"]}, key=str.lower)
    src_prices = [int(r["price_int"]) for r in src]
    src_min_price = min(src_prices)
    src_max_price = max(src_prices)

    with TestClient(app) as client:
        # 1. Facets match complete source catalogue
        f_res = client.get("/api/products/meta/facets")
        assert f_res.status_code == 200
        facets = f_res.json()
        assert facets["total_products"] == 5000
        assert facets["brands"] == src_brands
        assert facets["categories"] == src_categories
        assert facets["sub_categories"] == src_subcats
        assert facets["price_min"] == src_min_price
        assert facets["price_max"] == src_max_price
        assert facets["global_price_min"] == src_min_price
        assert facets["global_price_max"] == src_max_price
        assert len(facets["sizes"]) >= 25

        # 2. Every single brand individually (exact count + case-insensitive matching)
        for b in src_brands:
            expected_ids = {r["product_id"] for r in src if r["brand"] == b}
            res = client.post("/api/products/search", json={"brand": b, "limit": 100})
            assert res.status_code == 200
            data = res.json()
            assert data["total"] == len(expected_ids)
            assert {item["product_id"] for item in data["items"]}.issubset(expected_ids)
            assert all(item["brand"] == b for item in data["items"])

            # Case-insensitive check
            res_low = client.post("/api/products/search", json={"brand": b.lower(), "limit": 100})
            assert res_low.status_code == 200
            assert res_low.json()["total"] == len(expected_ids)

        # 3. Footwear / Shoes combined with each available brand
        fw_facets = client.get("/api/products/meta/facets", params={"category": "Footwear"}).json()
        expected_fw_brands = sorted({r["brand"] for r in src if r["category"] == "Footwear"}, key=str.lower)
        assert fw_facets["brands"] == expected_fw_brands

        for b in src_brands:
            expected_fw = {
                r["product_id"]
                for r in src
                if r["category"] == "Footwear" and r["brand"] == b
            }
            res = client.post(
                "/api/products/search",
                json={"category": "Footwear", "brand": b, "limit": 100},
            )
            assert res.status_code == 200
            assert res.json()["total"] == len(expected_fw)
            assert all(item["category"] == "Footwear" and item["brand"] == b for item in res.json()["items"])

        # 4, 5, 6, 7. Minimum, Maximum, Combined & Exact Boundary Price Filtering
        # Global min boundary
        at_min = client.post(
            "/api/products/search",
            json={"min_price": src_min_price, "max_price": src_min_price, "limit": 100},
        ).json()
        expected_at_min = {r["product_id"] for r in src if r["price_int"] == src_min_price}
        assert at_min["total"] == len(expected_at_min) >= 1
        assert {item["product_id"] for item in at_min["items"]} == expected_at_min
        assert all(item["price_inr"] == src_min_price for item in at_min["items"])

        # Global max boundary
        at_max = client.post(
            "/api/products/search",
            json={"min_price": src_max_price, "max_price": src_max_price, "limit": 100},
        ).json()
        expected_at_max = {r["product_id"] for r in src if r["price_int"] == src_max_price}
        assert at_max["total"] == len(expected_at_max) >= 1
        assert {item["product_id"] for item in at_max["items"]} == expected_at_max

        # Range with upper boundary inside Footwear
        fw_max = max(int(r["price_int"]) for r in src if r["category"] == "Footwear")
        fw_range = client.post(
            "/api/products/search",
            json={"category": "Footwear", "min_price": 2000, "max_price": fw_max, "limit": 100},
        ).json()
        expected_fw_range = {
            r["product_id"]
            for r in src
            if r["category"] == "Footwear" and 2000 <= r["price_int"] <= fw_max
        }
        assert fw_range["total"] == len(expected_fw_range) >= 1
        assert all(2000 <= p["price_inr"] <= fw_max for p in fw_range["items"])

        # Range above catalogue max returns honest 0 results
        high_range = client.post(
            "/api/products/search",
            json={"min_price": 15000, "max_price": 20000, "limit": 100},
        ).json()
        assert high_range["total"] == 0
        assert high_range["items"] == []

        # 8. Category + Brand + Price combination
        fw_brand = expected_fw_brands[0]
        combo = client.post(
            "/api/products/search",
            json={
                "category": "Footwear",
                "brand": fw_brand,
                "min_price": 1000,
                "max_price": 3000,
                "limit": 100,
            },
        ).json()
        expected_combo = {
            r["product_id"]: r["price_int"]
            for r in src
            if r["category"] == "Footwear" and r["brand"] == fw_brand and 1000 <= r["price_int"] <= 3000
        }
        assert combo["total"] == len(expected_combo) >= 1
        for item in combo["items"]:
            assert item["price_inr"] == expected_combo[item["product_id"]]

        # Electronics + brand + price
        el_brand = sorted({r["brand"] for r in src if r["category"] == "Electronics Accessories"}, key=str.lower)[0]
        el_combo = client.post(
            "/api/products/search",
            json={"category": "Electronics Accessories", "brand": el_brand, "max_price": 2000, "limit": 100},
        ).json()
        expected_el = {
            r["product_id"]
            for r in src
            if r["category"] == "Electronics Accessories" and r["brand"] == el_brand and r["price_int"] <= 2000
        }
        assert el_combo["total"] == len(expected_el)

        # Kitchen + price
        kit_combo = client.post(
            "/api/products/search",
            json={"category": "Home & Kitchen", "min_price": 500, "max_price": 1500, "limit": 100},
        ).json()
        expected_kit = {
            r["product_id"]
            for r in src
            if r["category"] == "Home & Kitchen" and 500 <= r["price_int"] <= 1500
        }
        assert kit_combo["total"] == len(expected_kit) >= 1

        # 9. Material + Category (including Footwear upper_material & sole_material + Curtains cotton)
        fw_mesh = client.post(
            "/api/products/search",
            json={"category": "Footwear", "material": "mesh", "limit": 100},
        ).json()
        expected_fw_mesh = {
            r["product_id"]
            for r in src
            if r["category"] == "Footwear"
            and (
                str(r["attrs"].get("upper_material", "")).lower() == "mesh"
                or str(r["attrs"].get("sole_material", "")).lower() == "mesh"
                or str(r["attrs"].get("material", "")).lower() == "mesh"
            )
        }
        assert fw_mesh["total"] == len(expected_fw_mesh) >= 1

        curtain_cotton = client.post(
            "/api/products/search",
            json={"sub_category": "Curtains", "material": "cotton", "limit": 100},
        ).json()
        expected_curtain = {
            r["product_id"]
            for r in src
            if r["sub_category"] == "Curtains" and str(r["attrs"].get("material", "")).lower() == "cotton"
        }
        assert curtain_cotton["total"] == len(expected_curtain) >= 1

        # 10. Size filter + Reset state check
        fw_uk8 = client.post(
            "/api/products/search",
            json={"category": "Footwear", "size": "UK 8", "limit": 100},
        ).json()
        expected_uk8 = {
            r["product_id"]
            for r in src
            if r["category"] == "Footwear" and "UK 8" in (r["attrs"].get("sizes") or [])
        }
        assert fw_uk8["total"] == len(expected_uk8) >= 1

        reset_res = client.post("/api/products/search", json={"limit": 18, "offset": 0}).json()
        assert reset_res["total"] == 5000
        assert len(reset_res["items"]) == 18

        # 11. Exact SKU search (hyphenated ID)
        sample_sku = src[0]["product_id"]
        sku_res = client.post("/api/products/search", json={"query": sample_sku, "limit": 5}).json()
        assert sku_res["total"] >= 1
        assert sku_res["items"][0]["product_id"] == sample_sku
        sku_low = client.post("/api/products/search", json={"query": sample_sku.lower(), "limit": 5}).json()
        assert sku_low["total"] >= 1
        assert sku_low["items"][0]["product_id"] == sample_sku
