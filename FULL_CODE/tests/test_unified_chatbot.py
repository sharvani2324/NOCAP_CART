"""Unified Chatbot Verification: product, policy, mixed product+policy, and missing-info queries."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database.repository import LocalMemoryRepository
from app.retrieval.catalogue_loader import CatalogueIndex
from app.retrieval.policy_loader import PolicyIndex
from app.services.assistant_service import AssistantService


@pytest.fixture(scope="module")
def unified_assistant():
    data_dir = get_settings().resolve_data_dir()
    assert data_dir is not None
    cat = CatalogueIndex.from_csv(data_dir / "catalogue.csv")
    pol = PolicyIndex.from_markdown(data_dir / "policy.md")
    return AssistantService(cat, pol, LocalMemoryRepository())


def test_unified_product_question(unified_assistant):
    res = unified_assistant.process_turn("Show me cotton kurtas under ₹1,500.", persist=False)
    assert res.action == "answer"
    assert res.question_kind == "product"
    assert len(res.cited_product_ids) >= 1
    assert len(res.products) >= 1
    assert res.cited_policy_sections == []


def test_unified_return_policy_question(unified_assistant):
    res = unified_assistant.process_turn("What is the return policy?", persist=False)
    assert res.action == "answer"
    assert res.question_kind == "policy"
    assert "1.1" in res.cited_policy_sections
    assert "30 days" in res.answer_text
    assert res.products == []


def test_unified_shipping_question(unified_assistant):
    res = unified_assistant.process_turn("Free delivery kitne ke order pe milti hai?", persist=False)
    assert res.action == "answer"
    assert res.question_kind == "policy"
    assert "2.1" in res.cited_policy_sections
    assert "₹499" in res.answer_text


def test_unified_cancellation_question(unified_assistant):
    res = unified_assistant.process_turn("Can I cancel my order after dispatch?", persist=False)
    assert res.action == "answer"
    assert res.question_kind == "policy"
    assert "5.2" in res.cited_policy_sections
    assert "cannot be cancelled" in res.answer_text.lower()


def test_unified_mixed_product_and_policy_questions(unified_assistant):
    # 1. Mixed product + non-returnable in-ear audio policy (6.2)
    r1 = unified_assistant.process_turn(
        "Can I return Chargit QuillBolt red earphones after opening the seal?",
        persist=False,
    )
    assert r1.action == "answer"
    assert r1.question_kind == "mixed"
    assert "SKU-LIF2LAV2" in r1.cited_product_ids
    assert "6.2" in r1.cited_policy_sections
    assert len(r1.products) == 1
    assert r1.stated_prices[0].price_inr == 249

    # 2. Mixed product + shipping fee check (price ₹249 < ₹499 threshold -> Policy 2.1)
    r2 = unified_assistant.process_turn(
        "Will Chargit QuillBolt red earphones have a delivery charge?",
        persist=False,
    )
    assert r2.action == "answer"
    assert r2.question_kind == "mixed"
    assert "SKU-LIF2LAV2" in r2.cited_product_ids
    assert "2.1" in r2.cited_policy_sections
    assert "₹49" in r2.answer_text

    # 3. Mixed product + COD check (Policy 4.2)
    r3 = unified_assistant.process_turn(
        "Is COD available on Zentrix DriftEdge 900 white mouse?",
        persist=False,
    )
    assert r3.action == "answer"
    assert r3.question_kind == "mixed"
    assert "SKU-5TNRREE0" in r3.cited_product_ids
    assert "4.2" in r3.cited_policy_sections
    assert "₹10,000" in r3.answer_text


def test_unified_missing_information_refusals(unified_assistant):
    # Missing product attribute -> unknown -> refuse
    r1 = unified_assistant.process_turn(
        "Trailnest DriftAir pink running shoe water resistant hai?",
        persist=False,
    )
    assert r1.action == "refuse"
    assert "SKU-ADV9HAT4" in r1.cited_product_ids

    # Missing policy topic -> clearly states not specified in official policy
    r2 = unified_assistant.process_turn("Do you offer Saffron coins or EMI?", persist=False)
    assert r2.action == "refuse"
    assert "not specified in the official policy" in r2.answer_text.lower()
    assert r2.cited_policy_sections == []
