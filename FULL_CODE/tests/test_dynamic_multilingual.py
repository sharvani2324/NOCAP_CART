"""Dynamic Catalogue, Policy, Multilingual (English/Hindi/Hinglish), and Grounding Tests."""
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
def dyn_assistant():
    data_dir = get_settings().resolve_data_dir()
    assert data_dir is not None
    cat = CatalogueIndex.from_csv(data_dir / "catalogue.csv")
    pol = PolicyIndex.from_markdown(data_dir / "policy.md")
    return AssistantService(cat, pol, LocalMemoryRepository())


def test_section_10a_product_discovery_dynamic(dyn_assistant):
    # Smartphone / Mobile phone verified absent across 5,000 products
    for q in ("Smartphone", "Mobile phone", "Android phone", "Samsung smartphone"):
        r = dyn_assistant.process_turn(q, persist=False)
        assert r.action == "refuse"
        assert "5,000" in r.answer_text
        assert r.cited_product_ids == []

    # Cotton curtains & budget filter
    r_curt = dyn_assistant.process_turn("Cotton curtains", persist=False)
    assert r_curt.action == "answer"
    assert len(r_curt.products) >= 1
    assert all(p.sub_category == "Curtains" and p.attributes.get("material") == "cotton" for p in r_curt.products)

    r_under = dyn_assistant.process_turn("Curtains under ₹1,000", persist=False)
    assert r_under.action == "answer"
    assert all(p.sub_category == "Curtains" and p.price_inr <= 1000 for p in r_under.products)

    # Brand discovery
    r_brand = dyn_assistant.process_turn("Show me Kitchora products", persist=False)
    assert r_brand.action == "answer"
    assert all(p.brand == "Kitchora" for p in r_brand.products)

    # Attribute discovery
    r_bt = dyn_assistant.process_turn("Products with Bluetooth", persist=False)
    assert r_bt.action == "answer"
    assert len(r_bt.products) >= 2

    r_bat = dyn_assistant.process_turn("Headphones with long battery life", persist=False)
    assert r_bat.action == "answer"
    assert len(r_bat.products) >= 2
    assert r_bat.products[0].attributes.get("battery_life_hours", 0) >= 30


def test_section_10b_product_comparison_dynamic(dyn_assistant):
    r = dyn_assistant.process_turn("Compare two available kettles", persist=False)
    assert r.action == "answer"
    assert len(r.cited_product_ids) == 2
    assert len(r.stated_prices) == 2
    assert all(p.sub_category == "Electric Kettles" and p.stock_status != "out_of_stock" for p in r.products)


def test_section_10c_dynamic_policy_paraphrases(dyn_assistant):
    cases = [
        ("What is your return policy?", "1.1"),
        ("Can I return something if I don't like it?", "1.1"),
        ("How many days do I have to return a product?", "1.1"),
        ("Will I get my money back?", "1.5"),
        ("Is delivery free?", "2.1"),
        ("How much should I order to get free delivery?", "2.1"),
        ("Can I cancel my order?", "5.1"),
        ("What is the warranty policy?", "3.1"),
        ("Can I return a damaged product?", "1.7"),
    ]
    for q, expected_sec in cases:
        r = dyn_assistant.process_turn(q, persist=False)
        assert r.action == "answer", f"Failed on {q}: {r.answer_text}"
        assert expected_sec in r.cited_policy_sections, f"{q} cited {r.cited_policy_sections}"


def test_section_10d_multilingual_and_typos(dyn_assistant):
    # Hindi Devanagari
    r_hi = dyn_assistant.process_turn("मुझे कॉटन के पर्दे दिखाओ।", persist=False)
    assert r_hi.action == "answer"
    assert len(r_hi.products) >= 1
    assert all(p.sub_category == "Curtains" and p.attributes.get("material") == "cotton" for p in r_hi.products)

    # Hinglish policy paraphrases
    r_del = dyn_assistant.process_turn("Kitne ke order pe free delivery milti hai?", persist=False)
    assert r_del.action == "answer" and "2.1" in r_del.cited_policy_sections

    r_ret = dyn_assistant.process_turn("Return kaise kar sakte hain?", persist=False)
    assert r_ret.action == "answer" and "1.4" in r_ret.cited_policy_sections

    r_can = dyn_assistant.process_turn("Order cancel kar sakta hoon?", persist=False)
    assert r_can.action == "answer" and "5.1" in r_can.cited_policy_sections

    # Typos
    r_typo = dyn_assistant.process_turn("cottan curtan under 1000", persist=False)
    assert r_typo.action == "answer"
    assert all(p.sub_category == "Curtains" and p.price_inr <= 1000 for p in r_typo.products)


def test_section_10e_grounding_refusals(dyn_assistant):
    r_ooc = dyn_assistant.process_turn("Quantum Hoverboard 3000", persist=False)
    assert r_ooc.action == "refuse"

    r_missing_attr = dyn_assistant.process_turn("Trailnest DriftAir pink running shoe water resistant hai?", persist=False)
    assert r_missing_attr.action == "refuse"

    r_pol_gap = dyn_assistant.process_turn("Can I pay in monthly EMI?", persist=False)
    assert r_pol_gap.action == "refuse"
    assert "not specified in the official policy" in r_pol_gap.answer_text.lower()
