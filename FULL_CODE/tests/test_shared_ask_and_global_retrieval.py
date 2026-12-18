"""Global Catalogue-Wide ASK Flow, Shared Context, Follow-ups, and Nuanced Evidence Tests."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.repository import LocalMemoryRepository  # type: ignore[import-not-found]
from app.retrieval.attribute_engine import AttributeEngine  # type: ignore[import-not-found]
from app.retrieval.catalogue_loader import CatalogueIndex  # type: ignore[import-not-found]
from app.retrieval.policy_loader import PolicyIndex  # type: ignore[import-not-found]
from app.services.assistant_service import AssistantService  # type: ignore[import-not-found]
from app.verification.comparator import ProductComparator  # type: ignore[import-not-found]

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "R3_Grounded_Shopping_Assistant" / "data"


def _build_assistant() -> tuple[CatalogueIndex, AssistantService]:
    cat = CatalogueIndex.from_csv(DATA_DIR / "catalogue.csv")
    pol = PolicyIndex.from_markdown(DATA_DIR / "policy.md")
    svc = AssistantService(catalogue=cat, policy=pol, repository=LocalMemoryRepository())
    return cat, svc


def test_ask_button_and_followups_across_all_10_categories() -> None:
    """Verify ASK flow succeeds on representative items across all 10 categories without hardcoded fixes."""
    cat, svc = _build_assistant()

    # Pick at least 1 real product from every one of the 10 catalogue categories
    picked_by_cat: Dict[str, Dict[str, Any]] = {}
    # Prioritize tricky subcategories mentioned across audits + 1 per every remaining category
    priority_skus = [
        "SKU-Q5D8RXEY",  # Apparel / Jeans (cotton denim)
        "SKU-263N9FBK",  # Bags & Luggage / Handbags (Women's Jute Sling Bag)
        "SKU-3A2RJY17",  # Beauty & Personal Care / Face Wash (Activated Charcoal)
        "SKU-0RHN53CD",  # Electronics Accessories / Wired Earphones (3.5 mm)
        "SKU-025QCQB5",  # Small Appliances / Fans (400 mm)
        "SKU-4X7NGAYX",  # Home & Kitchen / Frying Pans (Triply Stainless Steel)
        "SKU-2OLFVEZH",  # Sports & Fitness / Dumbbells (Neoprene Coated)
        "SKU-4BRZDRQF",  # Stationery & Office / Colours & Crayons (Colour Pencils)
        "SKU-1M8AD3AH",  # Toys & Games / Soft Toys (60 cm)
    ]
    for pid in priority_skus:
        p = cat.by_id[pid]
        picked_by_cat[p["category"]] = p
    for p in cat.products:
        if p["category"] not in picked_by_cat:
            picked_by_cat[p["category"]] = p
        if len(picked_by_cat) == len(cat.categories):
            break

    assert set(picked_by_cat.keys()) == set(cat.categories)

    # Test ASK on all 10 categories sequentially + switching context without bleeding
    prev_cid: str | None = None
    for category, p in picked_by_cat.items():
        ask_msg = f"Tell me verified price, stock and specs for {p['title']} ({p['product_id']})"
        resp = svc.process_turn(
            message=ask_msg,
            conversation_id=prev_cid,
            selected_product_id=p["product_id"],
            reset_context=True,
            persist=True,
        )
        assert resp.action == "answer", f"ASK failed for {category} / {p['product_id']}: {resp.answer_text}"
        assert p["product_id"] in resp.cited_product_ids
        assert resp.products and resp.products[0].product_id == p["product_id"]
        assert resp.state.selected_product_id == p["product_id"]
        prev_cid = resp.conversation_id

        # Follow-up question without re-sending selected_product_id
        f_resp = svc.process_turn(
            message="What is its warranty?",
            conversation_id=prev_cid,
            persist=True,
        )
        assert p["product_id"] in f_resp.cited_product_ids, f"Lost context on follow-up for {p['product_id']}"


def test_selected_product_multiturn_spec_and_compare_followups() -> None:
    """Verify multi-turn attribute lookup, honest refusal on missing spec, and peer compare."""
    cat, svc = _build_assistant()

    # Select a Wireless Earbuds product with battery life & bluetooth
    earbud = next(p for p in cat.products if p["sub_category"] == "Wireless Earbuds")
    t1 = svc.process_turn(
        message=f"Tell me verified price, stock and specs for {earbud['title']} ({earbud['product_id']})",
        selected_product_id=earbud["product_id"],
        reset_context=True,
        persist=True,
    )
    assert t1.action == "answer"
    cid = t1.conversation_id

    t2 = svc.process_turn(message="What is its battery life?", conversation_id=cid, persist=True)
    assert t2.action == "answer"
    assert earbud["product_id"] in t2.cited_product_ids

    t3 = svc.process_turn(message="Does it support Bluetooth?", conversation_id=cid, persist=True)
    assert t3.action == "answer"
    assert earbud["product_id"] in t3.cited_product_ids

    t4 = svc.process_turn(message="Compare it with another available headphone", conversation_id=cid, persist=True)
    assert t4.action == "answer"
    assert len(t4.cited_product_ids) == 2
    assert earbud["product_id"] in t4.cited_product_ids

    # Missing/unverified attribute on jeans
    jeans = cat.by_id["SKU-Q5D8RXEY"]
    j1 = svc.process_turn(
        message=f"Tell me verified price, stock and specs for {jeans['title']} ({jeans['product_id']})",
        selected_product_id=jeans["product_id"],
        reset_context=True,
        persist=True,
    )
    assert j1.action == "answer"
    j2 = svc.process_turn(message="Does it have waterproof rating?", conversation_id=j1.conversation_id, persist=True)
    assert j2.action == "refuse"
    assert jeans["product_id"] in j2.cited_product_ids


def test_global_natural_language_and_nuanced_evidence_distinctions() -> None:
    """Verify natural-language searches, compound materials, categories, and non-equivalence."""
    _, svc = _build_assistant()

    # Compound materials, gender-in-title, ink colour, fan sweep mm, dimension in Laptop Sleeve
    for q in (
        "cotton denim jeans",
        "triply stainless steel frying pan",
        "women's jute sling bag",
        "gel pens red ink pack of 5",
        "table fan 400 mm",
        "laptop sleeve up to 13 inch",
        "show wearable products",
    ):
        r = svc.process_turn(message=q, persist=False)
        assert r.action == "answer", f"Search unexpectedly failed for '{q}': {r.answer_text}"
        assert len(r.cited_product_ids) >= 1

    # Technically distinct properties must NEVER be falsely conflated
    r_faded = svc.process_turn(message="faded jeans", persist=False)
    assert r_faded.action == "refuse"

    r_wp_shoes = svc.process_turn(message="waterproof shoes", persist=False)
    assert r_wp_shoes.action == "refuse"

    r_gold_jewel = svc.process_turn(message="gold-plated jewellery", persist=False)
    assert r_gold_jewel.action == "refuse"


def test_category_counts_warranty_and_not_applicable_vs_not_specified() -> None:
    """Verify preserved category counts, comparison explanations, and NOT APPLICABLE vs NOT SPECIFIED."""
    cat, svc = _build_assistant()

    # 1. Exact official category counts preserved
    _, _, facets = svc.search_engine.browse_with_facets()
    cat_counts = {o["value"]: o["count"] for o in facets["category_options"]}
    assert cat_counts == {
        "Apparel": 900,
        "Bags & Luggage": 400,
        "Beauty & Personal Care": 550,
        "Electronics Accessories": 450,
        "Footwear": 550,
        "Home & Kitchen": 650,
        "Small Appliances": 350,
        "Sports & Fitness": 450,
        "Stationery & Office": 350,
        "Toys & Games": 350,
    }

    # 2. Warranty investigation on product WITH warranty_months vs product WITHOUT warranty
    with_w = next(p for p in cat.products if (p.get("attributes") or {}).get("warranty_months") is not None)
    without_w = next(p for p in cat.products if "warranty_months" not in (p.get("attributes") or {}) and p["sub_category"] == "Jeans")

    w_res = svc.process_turn(
        message="What is its warranty?",
        selected_product_id=with_w["product_id"],
        reset_context=True,
        persist=False,
    )
    assert w_res.action == "answer"
    assert str(with_w["attributes"]["warranty_months"]) in w_res.answer_text

    nw_res = svc.process_turn(
        message="What is its warranty?",
        selected_product_id=without_w["product_id"],
        reset_context=True,
        persist=False,
    )
    assert nw_res.action == "answer"
    assert "This product does not include a brand warranty, according to Policy 3.1" in nw_res.answer_text
    assert "3.1" in nw_res.cited_policy_sections

    # 3. NOT APPLICABLE vs NOT SPECIFIED on Size & Comparison unverified notes
    fan = next(p for p in cat.products if p["sub_category"] == "Fans")
    size_na = svc.process_turn(
        message="What sizes are available?",
        selected_product_id=fan["product_id"],
        reset_context=True,
        persist=False,
    )
    assert size_na.action == "refuse"
    assert "Size is not applicable to this type of product" in size_na.answer_text

    comp = ProductComparator(cat)
    cmp_res = comp.compare([without_w["product_id"], fan["product_id"]])
    for u in cmp_res.unverified_specs:
        assert "Information unavailable for SKU-" not in u["note"]
        assert "Warranty duration is not specified in catalogue." not in u["note"]
    w_notes = [u for u in cmp_res.unverified_specs if u["field"] == "warranty_months"]
    assert w_notes and "Policy 3.1" in w_notes[0]["note"]
    sz_notes = [u for u in cmp_res.unverified_specs if u["field"] == "sizes"]
    assert sz_notes and "Size is not applicable to" in sz_notes[0]["note"]


def test_present_false_zero_empty_missing_and_multi_attribute_semantics() -> None:
    """Verify all 12 Section 8 cases: present, false, missing, empty, zero, warranty 3.1, variants, multi-attr."""
    cat, svc = _build_assistant()

    # 1. Explicit False vs True booleans (water_resistant=False, wired wireless=False)
    wr_false = next(p for p in cat.products if (p.get("attributes") or {}).get("water_resistant") is False)
    r_false = svc.process_turn(
        message="Is it water-resistant?",
        selected_product_id=wr_false["product_id"],
        reset_context=True,
        persist=False,
    )
    assert r_false.action == "answer"
    assert "not water-resistant" in r_false.answer_text.lower()

    wired_item = next(p for p in cat.products if (p.get("attributes") or {}).get("connectivity") == "wired")
    r_wired = svc.process_turn(
        message="Is it wireless?",
        selected_product_id=wired_item["product_id"],
        reset_context=True,
        persist=False,
    )
    assert r_wired.action == "answer"
    assert "does not support wireless connectivity" in r_wired.answer_text.lower()

    # 2. Explicit 0 review_count + empty NULL rating preserved honestly
    zero_rev = next(p for p in cat.products if p["review_count"] == 0 and p["rating"] is None)
    has_rc, rc_val = AttributeEngine.get_field(zero_rev, "review_count")
    has_r, r_val = AttributeEngine.get_field(zero_rev, "rating")
    assert has_rc is True and rc_val == 0
    assert has_r is False and r_val is None

    r_rating = svc.process_turn(
        message="What is its customer rating?",
        selected_product_id=zero_rev["product_id"],
        reset_context=True,
        persist=False,
    )
    assert r_rating.action == "answer"
    assert "No customer rating is available" in r_rating.answer_text
    assert "0 reviews" in r_rating.answer_text

    # 3. Empty string & empty list treated as missing (not false/zero), numeric 0 treated as present
    synthetic_edge = {
        "product_id": "SKU-TESTZERO",
        "title": "Edge Case Product",
        "brand": "TestBrand",
        "category": "Apparel",
        "sub_category": "Jeans",
        "description": "",
        "price_inr": 999,
        "mrp_inr": 999,
        "stock_status": "in_stock",
        "rating": None,
        "review_count": 0,
        "attributes": {"material": "", "sizes": [], "battery_life_hours": 0, "water_resistant": False},
    }
    assert AttributeEngine.get_field(synthetic_edge, "material") == (False, None)
    assert AttributeEngine.get_field(synthetic_edge, "sizes") == (False, None)
    assert AttributeEngine.get_field(synthetic_edge, "description") == (False, None)
    assert AttributeEngine.get_field(synthetic_edge, "battery_life_hours") == (True, 0)
    assert AttributeEngine.get_field(synthetic_edge, "water_resistant") == (True, False)

    # 4. Multi-attribute question on a single product across categories
    jeans = cat.by_id["SKU-Q5D8RXEY"]
    multi_res = svc.process_turn(
        message="What is its material, colour, and warranty?",
        selected_product_id=jeans["product_id"],
        reset_context=True,
        persist=False,
    )
    assert multi_res.action == "answer"
    assert "cotton denim" in multi_res.answer_text.lower()
    assert "grey" in multi_res.answer_text.lower()
    assert "policy 3.1" in multi_res.answer_text.lower()
    assert "3.1" in multi_res.cited_policy_sections

    # 5. Distinct variants remain separate (colour distinction: navy != blue)
    navy_item = next(p for p in cat.products if (p.get("attributes") or {}).get("colour") == "navy" and p["sub_category"] == "Kurtas")
    c_res = svc.process_turn(
        message="What colour is it?",
        selected_product_id=navy_item["product_id"],
        reset_context=True,
        persist=False,
    )
    assert c_res.action == "answer"
    assert "navy" in c_res.answer_text.lower()


