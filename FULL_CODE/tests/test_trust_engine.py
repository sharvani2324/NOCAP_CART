"""Comprehensive Trust Engine, Attribute Engine, Multi-Turn & Submission Tests."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # type: ignore[import-not-found]
from app.database.repository import LocalMemoryRepository  # type: ignore[import-not-found]
from app.evaluation.evaluator_bridge import run_official_dev_evaluation  # type: ignore[import-not-found]
from app.retrieval.attribute_engine import AttributeEngine  # type: ignore[import-not-found]
from app.retrieval.catalogue_loader import CatalogueIndex  # type: ignore[import-not-found]
from app.retrieval.policy_loader import PolicyIndex  # type: ignore[import-not-found]
from app.services.assistant_service import AssistantService  # type: ignore[import-not-found]
from app.verification.comparator import ProductComparator  # type: ignore[import-not-found]
from app.verification.evidence_validator import EvidenceValidator  # type: ignore[import-not-found]


@pytest.fixture(scope="module")
def assistant_ctx():
    settings = get_settings()
    data_dir = settings.resolve_data_dir()
    assert data_dir is not None, "Official R3 data directory must exist for test suite."
    cat = CatalogueIndex.from_csv(data_dir / "catalogue.csv")
    pol = PolicyIndex.from_markdown(data_dir / "policy.md")
    repo = LocalMemoryRepository()
    asst = AssistantService(cat, pol, repo)
    return settings, cat, pol, repo, asst


def test_out_of_catalogue_laptop_refused(assistant_ctx):
    _, _, _, _, asst = assistant_ctx
    res = asst.process_turn("Find a laptop under ₹50,000 with 16GB RAM.", persist=False)
    assert res.action == "refuse"
    assert res.stated_prices == []


def test_budget_and_exact_material_cotton_kurta(assistant_ctx):
    _, cat, _, _, asst = assistant_ctx
    res = asst.process_turn("cotton kurta under 1500", persist=False)
    assert res.action == "answer"
    assert len(res.cited_product_ids) >= 1
    for pid in res.cited_product_ids:
        prod = cat.by_id[pid]
        assert prod["sub_category"] == "Kurtas"
        assert prod["attributes"].get("material") == "cotton"
        assert prod["price_inr"] <= 1500


def test_clarify_on_different_prices(assistant_ctx):
    _, _, _, _, asst = assistant_ctx
    res = asst.process_turn("Green running shoes kitne ke hai?", persist=False)
    assert res.action == "clarify"
    assert len(res.cited_product_ids) >= 2
    assert len(res.clarification_options) >= 2


def test_clarify_on_different_stock_statuses(assistant_ctx):
    _, _, _, _, asst = assistant_ctx
    res = asst.process_turn("Sanchayo NimbusMax steel container set stock me hai?", persist=False)
    assert res.action == "clarify"
    assert set(res.cited_product_ids) == {"SKU-MWGEAUCR", "SKU-SEU9NIIX"}


def test_answer_when_variants_share_same_price(assistant_ctx):
    _, cat, _, _, asst = assistant_ctx
    # Zentrix AmberAir 10000 mAh Power Bank has 3 colours all at ₹839
    res = asst.process_turn("Zentrix AmberAir power bank price?", persist=False)
    assert res.action == "answer"
    assert len(res.cited_product_ids) >= 1
    for sp in res.stated_prices:
        assert sp.price_inr == cat.by_id[sp.product_id]["price_inr"]


def test_missing_attribute_is_unknown_refuse(assistant_ctx):
    _, _, _, _, asst = assistant_ctx
    res = asst.process_turn("Trailnest DriftAir pink running shoe water resistant hai?", persist=False)
    assert res.action == "refuse"
    assert "SKU-ADV9HAT4" in res.cited_product_ids


def test_explicit_false_attribute_answers_no(assistant_ctx):
    _, _, _, _, asst = assistant_ctx
    res = asst.process_turn("Ghoomo EchoTrek black duffel water resistant hai kya", persist=False)
    assert res.action == "answer"
    assert any(sf.field == "water_resistant" and sf.value is False for sf in res.stated_facts)


def test_missing_never_converted_to_false_in_attribute_engine():
    dummy = {
        "product_id": "SKU-TEST1",
        "title": "Test Item",
        "brand": "Test",
        "category": "Footwear",
        "sub_category": "Running Shoes",
        "description": "Desc",
        "price_inr": 500,
        "mrp_inr": 700,
        "stock_status": "in_stock",
        "rating": None,
        "review_count": 0,
        "attributes": {"colour": "black"},
    }
    present, val = AttributeEngine.get_field(dummy, "water_resistant")
    assert present is False
    assert val is None


def test_comparison_preserves_missing_as_not_specified(assistant_ctx):
    _, cat, _, _, _ = assistant_ctx
    comp = ProductComparator(cat)
    res = comp.compare(["SKU-002OFXUN", "SKU-008C8AQI"])
    assert len(res.products) == 2
    hooded_row = next(r for r in res.rows if r.field == "hooded")
    assert hooded_row.values["SKU-002OFXUN"] == "Not specified in catalogue."
    assert hooded_row.values["SKU-008C8AQI"] is True


def test_policy_and_policy_gap(assistant_ctx):
    _, _, _, _, asst = assistant_ctx
    r1 = asst.process_turn("What is the return policy?", persist=False)
    assert r1.action == "answer"
    assert "1.1" in r1.cited_policy_sections

    r2 = asst.process_turn("saffron coins ya loyalty points kaise milte hai", persist=False)
    assert r2.action == "refuse"
    assert r2.cited_policy_sections == []


def test_multiturn_kettle_funnel_and_clarification_followup(assistant_ctx):
    _, _, _, _, asst = assistant_ctx
    cid = "C-PYTEST-FUNNEL"
    t1 = asst.process_turn("1.5 litre ki kettle chahiye", conversation_id=cid, persist=True)
    assert t1.action == "answer"
    t2 = asst.process_turn("glass wali ho", conversation_id=cid, persist=True)
    assert len(t2.cited_product_ids) >= 2
    t3 = asst.process_turn("inme sabse sasti kitne ki hai?", conversation_id=cid, persist=True)
    assert t3.action == "answer"
    assert len(t3.cited_product_ids) == 1

    # Clarification + variant selection
    cid2 = "C-PYTEST-CLARIFY"
    c1 = asst.process_turn("strikeforce vistaair yoga mat kitne ki hai", conversation_id=cid2, persist=True)
    assert c1.action == "clarify"
    c2 = asst.process_turn("lavender wali", conversation_id=cid2, persist=True)
    assert c2.action == "answer"
    assert c2.cited_product_ids == ["SKU-ZTDEN5U0"]
    assert c2.stated_prices[0].price_inr == 779

    # Laptop backpack 17-inch multi-turn funnel
    cid3 = "C-PYTEST-BACKPACK"
    b1 = asst.process_turn("laptop wala backpack chahiye", conversation_id=cid3, persist=True)
    assert b1.action == "answer"
    b2 = asst.process_turn("17 inch wala laptop aana chahiye", conversation_id=cid3, persist=True)
    assert b2.action == "answer"
    assert len(b2.cited_product_ids) >= 2
    b3 = asst.process_turn("ghoomo wala kitne ka hai", conversation_id=cid3, persist=True)
    assert b3.action == "clarify"
    assert len(b3.cited_product_ids) == 4


def test_retailer_url_never_invented(assistant_ctx):
    _, cat, _, _, _ = assistant_ctx
    for p in cat.products[:50]:
        out = CatalogueIndex.to_product_out(p)
        assert out.retailer_url is None


def test_price_integrity_validator_strips_hallucinated_rupee(assistant_ctx):
    _, cat, pol, _, _ = assistant_ctx
    validator = EvidenceValidator(cat, pol)
    res = validator.sanitize_and_validate(
        action="answer",
        answer_text="This product costs ₹99,999 today!",
        cited_product_ids=["SKU-002OFXUN"],
        cited_policy_sections=[],
        stated_prices=[{"product_id": "SKU-002OFXUN", "price_inr": 99999}],
        stated_facts=[],
        conv_texts=["price?"],
    )
    assert res["hallucinated_prices_blocked"] == 1
    assert "99,999" not in res["answer_text"]
    assert res["stated_prices"][0]["price_inr"] == cat.by_id["SKU-002OFXUN"]["price_inr"]


def test_official_dev_evaluator_high_accuracy(assistant_ctx):
    settings, _, _, repo, asst = assistant_ctx
    res = run_official_dev_evaluation(settings, asst, repo)
    rep = res["report"]
    assert rep["components"]["hallucinated_prices_total"] == 0
    assert rep["primary_score"] >= 0.95
