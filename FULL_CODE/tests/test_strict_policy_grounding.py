"""Validation tests for all 12 Strict Policy Grounding & Return Eligibility scenarios."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # type: ignore[import-not-found]
from app.database.repository import LocalMemoryRepository  # type: ignore[import-not-found]
from app.retrieval.catalogue_loader import CatalogueIndex  # type: ignore[import-not-found]
from app.retrieval.policy_loader import PolicyIndex  # type: ignore[import-not-found]
from app.services.assistant_service import AssistantService  # type: ignore[import-not-found]


def _build_svc(extra_products: list[dict] | None = None) -> AssistantService:
    data_dir = get_settings().resolve_data_dir()
    assert data_dir is not None
    base_cat = CatalogueIndex.from_csv(data_dir / "catalogue.csv")
    products = list(base_cat.products)
    if extra_products:
        products = products + extra_products
    cat = CatalogueIndex(products, source_name="test:strict_policy")
    pol = PolicyIndex.from_markdown(data_dir / "policy.md")
    return AssistantService(catalogue=cat, policy=pol, repository=LocalMemoryRepository())


def test_12_strict_policy_grounding_and_return_eligibility_scenarios() -> None:
    synthetic_products = [
        {
            "product_id": "SKU-TESTRETOK",
            "title": "TestBrand Classic Cotton Shirt - Blue",
            "brand": "TestBrand",
            "category": "Apparel",
            "sub_category": "Shirts",
            "description": "Classic cotton shirt.",
            "price_inr": 899,
            "mrp_inr": 1199,
            "discount_inr": 300,
            "stock_status": "in_stock",
            "rating": 4.2,
            "review_count": 10,
            "attributes": {"material": "cotton", "colour": "blue", "returnable": True},
            "retailer_url": None,
        },
        {
            "product_id": "SKU-TESTNONRET",
            "title": "TestBrand Limited Edition Mug - Black",
            "brand": "TestBrand",
            "category": "Home & Kitchen",
            "sub_category": "Mugs",
            "description": "Limited edition ceramic mug.",
            "price_inr": 499,
            "mrp_inr": 599,
            "discount_inr": 100,
            "stock_status": "in_stock",
            "rating": 4.0,
            "review_count": 5,
            "attributes": {"material": "ceramic", "non_returnable": True},
            "retailer_url": None,
        },
        {
            "product_id": "SKU-TESTCONFLICT",
            "title": "TestBrand Glow Face Wash - 100 ml",
            "brand": "TestBrand",
            "category": "Beauty & Personal Care",
            "sub_category": "Face Wash",
            "description": "Cleansing face wash.",
            "price_inr": 299,
            "mrp_inr": 349,
            "discount_inr": 50,
            "stock_status": "in_stock",
            "rating": 4.1,
            "review_count": 8,
            "attributes": {"volume_ml": 100, "returnable": True},
            "retailer_url": None,
        },
    ]

    svc = _build_svc(synthetic_products)

    # 1. Product explicitly marked returnable -> CASE A
    r1 = svc.process_turn(
        "Does this product have a return?",
        selected_product_id="SKU-TESTRETOK",
        persist=False,
    )
    assert r1.action == "answer"
    assert "SKU-TESTRETOK" in r1.cited_product_ids
    assert "1.1" in r1.cited_policy_sections
    assert "eligible for returns" in r1.answer_text.lower()

    # 2. Product explicitly marked non-returnable -> CASE B
    r2 = svc.process_turn(
        "Is this product non-returnable?",
        selected_product_id="SKU-TESTNONRET",
        persist=False,
    )
    assert r2.action == "answer"
    assert "SKU-TESTNONRET" in r2.cited_product_ids
    assert "non-returnable" in r2.answer_text.lower()

    r2b = svc.process_turn(
        "Does this product have a return?",
        selected_product_id="SKU-TESTNONRET",
        persist=False,
    )
    assert r2b.action == "answer"
    assert "not eligible for returns" in r2b.answer_text.lower()

    # 3 & 4 & 6. Product in ordinary category (no return attribute in catalogue) vs General 30-day policy -> CASE D
    r_gen = svc.process_turn("What is the return period?", persist=False)
    assert r_gen.action == "answer"
    assert "1.1" in r_gen.cited_policy_sections
    assert "30 days" in r_gen.answer_text

    r_jeans = svc.process_turn(
        "Does this product have a return?",
        selected_product_id="SKU-Q5D8RXEY",
        persist=False,
    )
    assert r_jeans.action == "refuse"
    assert "SKU-Q5D8RXEY" in r_jeans.cited_product_ids
    assert "1.1" in r_jeans.cited_policy_sections
    assert "30-day return policy for eligible products" in r_jeans.answer_text
    assert "couldn't confirm whether this particular product qualifies" in r_jeans.answer_text

    # 5 & 7. Non-returnable category (Face Wash 6.1 / Earphones 6.2) & damaged exception (1.7)
    r_ear = svc.process_turn(
        "Does this product have a return if damaged?",
        selected_product_id="SKU-LIF2LAV2",
        persist=False,
    )
    assert r_ear.action == "answer"
    assert "SKU-LIF2LAV2" in r_ear.cited_product_ids
    assert "6.2" in r_ear.cited_policy_sections
    assert "1.7" in r_ear.cited_policy_sections

    # 8. Ambiguous product reference -> CASE E ("Which product are you referring to?")
    r_amb = svc.process_turn("Does this product have a return?", persist=False)
    assert r_amb.action == "clarify"
    assert r_amb.answer_text == "Which product are you referring to?"

    # 9. Unsupported warranty question -> polite refusal
    r_war = svc.process_turn("Do you offer an extended lifetime warranty?", persist=False)
    assert r_war.action == "refuse"
    assert r_war.cited_policy_sections == []

    # 10. Unsupported payment-method question -> polite refusal
    r_pay = svc.process_turn("Do you accept Bitcoin or PayPal?", persist=False)
    assert r_pay.action == "refuse"
    assert r_pay.cited_policy_sections == []

    # 11. Conflicting catalogue (returnable=True) vs policy (Face Wash Section 6.1) -> refuse cleanly
    r_conf = svc.process_turn(
        "Is this product returnable?",
        selected_product_id="SKU-TESTCONFLICT",
        persist=False,
    )
    assert r_conf.action == "refuse"
    assert "SKU-TESTCONFLICT" in r_conf.cited_product_ids
    assert "conflicting return information" in r_conf.answer_text.lower()

    # 12. Paraphrase consistency ("Can this product be returned?" / "Is SKU-Q5D8RXEY eligible for returns?")
    for phrase in ("Can this product be returned?", "Is this particular product eligible for returns?"):
        r_para = svc.process_turn(phrase, selected_product_id="SKU-Q5D8RXEY", persist=False)
        assert r_para.action == "refuse"
        assert "couldn't confirm whether this particular product qualifies" in r_para.answer_text

    # No internal file paths or section counts leaked in customer-facing policy_proofs
    assert "data/policy.md" not in str(r_war.evidence.policy_proofs)
    assert "30 subsections" not in str(r_war.evidence.policy_proofs)
