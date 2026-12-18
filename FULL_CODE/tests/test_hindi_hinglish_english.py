"""Comprehensive Hindi, Hinglish, and English Multilingual Assistant Tests."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Tuple

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # type: ignore[import-not-found]
from app.database.repository import LocalMemoryRepository  # type: ignore[import-not-found]
from app.retrieval.catalogue_loader import CatalogueIndex  # type: ignore[import-not-found]
from app.retrieval.multilingual import detect_language  # type: ignore[import-not-found]
from app.retrieval.policy_loader import PolicyIndex  # type: ignore[import-not-found]
from app.services.assistant_service import AssistantService  # type: ignore[import-not-found]


def _has_devanagari(text: str) -> bool:
    return bool(re.search(r"[\u0900-\u097F]", text or ""))


@pytest.fixture(scope="module")
def assistant_env() -> Tuple[AssistantService, CatalogueIndex]:
    data_dir = get_settings().resolve_data_dir()
    assert data_dir is not None
    cat = CatalogueIndex.from_csv(data_dir / "catalogue.csv")
    pol = PolicyIndex.from_markdown(data_dir / "policy.md")
    return AssistantService(cat, pol, LocalMemoryRepository()), cat


def test_language_detection_accuracy() -> None:
    assert detect_language("मुझे अच्छे स्पोर्ट्स शूज़ दिखाओ।") == "hi"
    assert detect_language("इस प्रोडक्ट की कीमत कितनी है?") == "hi"
    assert detect_language("इनमें सबसे सस्ता कौन सा है?") == "hi"
    assert detect_language("Mujhe 2000 ke under shoes dikhao.") == "hinglish"
    assert detect_language("Is product mein warranty hai kya?") == "hinglish"
    assert detect_language("Ye backpack waterproof nahi hai kya?") == "hinglish"
    assert detect_language("Show me sports shoes under ₹2,000.") == "en"
    assert detect_language("Does it have warranty?") == "en"
    assert detect_language("Tell me about Kitchora kettles") == "en"


def test_parallel_product_discovery_across_three_languages(
    assistant_env: Tuple[AssistantService, CatalogueIndex],
) -> None:
    svc, _ = assistant_env

    # 1. Black shoes in Hindi, Hinglish, English retrieve same grounded black footwear
    r_hi = svc.process_turn("मुझे काले जूते दिखाओ।", persist=False)
    r_hl = svc.process_turn("Mujhe black shoes dikhao.", persist=False)
    r_en = svc.process_turn("Show me black shoes", persist=False)

    assert r_hi.action == r_hl.action == r_en.action == "answer"
    assert [p.product_id for p in r_hi.products] == [p.product_id for p in r_hl.products] == [p.product_id for p in r_en.products]
    assert all(str(p.attributes.get("colour", "")).lower() == "black" for p in r_hi.products)
    assert _has_devanagari(r_hi.answer_text)
    assert r_hl.evidence.parsed_constraints.get("language") == "hinglish"
    assert r_en.evidence.parsed_constraints.get("language") == "en"

    # 2. Hindi sports shoes + budget bags across languages
    r_sports = svc.process_turn("मुझे अच्छे स्पोर्ट्स शूज़ दिखाओ।", persist=False)
    assert r_sports.action == "answer" and len(r_sports.products) >= 1
    assert _has_devanagari(r_sports.answer_text)

    r_bag_hi = svc.process_turn("मुझे 2000 रुपये के अंदर बैग चाहिए।", persist=False)
    r_bag_hl = svc.process_turn("Mujhe 2000 ke under bag chahiye.", persist=False)
    r_bag_en = svc.process_turn("Show me bags under ₹2,000", persist=False)
    assert r_bag_hi.action == r_bag_hl.action == r_bag_en.action == "answer"
    assert all(p.price_inr <= 2000 and p.category == "Bags & Luggage" for p in r_bag_hi.products)
    assert all(p.price_inr <= 2000 and p.category == "Bags & Luggage" for p in r_bag_hl.products)
    assert all(p.price_inr <= 2000 and p.category == "Bags & Luggage" for p in r_bag_en.products)
    assert [p.product_id for p in r_bag_hi.products] == [p.product_id for p in r_bag_hl.products]


def test_multilingual_attribute_false_missing_and_warranty(
    assistant_env: Tuple[AssistantService, CatalogueIndex],
) -> None:
    svc, cat = assistant_env

    # Pick real products with explicit False vs missing attribute vs warranty_months
    prod_false_wr = next(p for p in cat.products if (p.get("attributes") or {}).get("water_resistant") is False)
    prod_no_wr = next(p for p in cat.products if "water_resistant" not in (p.get("attributes") or {}) and p["category"] == "Footwear")
    prod_with_war = next((p for p in cat.products if (p.get("attributes") or {}).get("warranty_months")), None)
    prod_no_war = next(p for p in cat.products if not (p.get("attributes") or {}).get("warranty_months"))

    # Explicit False in Hindi & Hinglish (negative question must confirm explicitly false, not missing)
    r_neg_hl = svc.process_turn(
        "Isme water resistant nahi hai kya?",
        selected_product_id=prod_false_wr["product_id"],
        reset_context=True,
        persist=False,
    )
    assert r_neg_hl.action == "answer"
    assert "false" in r_neg_hl.answer_text.lower() or "nahi" in r_neg_hl.answer_text.lower()

    r_neg_hi = svc.process_turn(
        "क्या यह वाटर रेजिस्टेंट नहीं है?",
        selected_product_id=prod_false_wr["product_id"],
        reset_context=True,
        persist=False,
    )
    assert r_neg_hi.action == "answer"
    assert _has_devanagari(r_neg_hi.answer_text)

    # Missing attribute in Hindi must refuse honestly (NOT treat missing as False)
    r_miss_hi = svc.process_turn(
        "क्या यह वाटरप्रूफ है?",
        selected_product_id=prod_no_wr["product_id"],
        reset_context=True,
        persist=False,
    )
    assert r_miss_hi.action == "refuse"
    assert _has_devanagari(r_miss_hi.answer_text)

    # Warranty exception Policy 3.1 when warranty_months missing (Hindi & Hinglish)
    r_war_hi = svc.process_turn(
        "क्या इसमें वारंटी मिलती है?",
        selected_product_id=prod_no_war["product_id"],
        reset_context=True,
        persist=False,
    )
    assert r_war_hi.action == "answer"
    assert "3.1" in r_war_hi.cited_policy_sections
    assert _has_devanagari(r_war_hi.answer_text)

    if prod_with_war is not None:
        r_war_has = svc.process_turn(
            "Is product mein warranty hai kya?",
            selected_product_id=prod_with_war["product_id"],
            reset_context=True,
            persist=False,
        )
        assert r_war_has.action == "answer"
        war_attrs = prod_with_war.get("attributes") or {}
        assert str(war_attrs["warranty_months"]) in r_war_has.answer_text


def test_multilingual_comparisons_and_external_brands(
    assistant_env: Tuple[AssistantService, CatalogueIndex],
) -> None:
    svc, _ = assistant_env

    r_cmp = svc.process_turn("Ye dono available kettles compare karo", persist=False)
    assert r_cmp.action == "answer"
    assert len(r_cmp.cited_product_ids) == 2
    assert r_cmp.evidence.parsed_constraints.get("language") == "hinglish"

    # External brand check in Hinglish -> honest verified refusal across 5,000 products
    r_nike = svc.process_turn("Nike ke running shoes dikhao", persist=False)
    assert r_nike.action == "refuse"
    assert "5,000" in r_nike.answer_text

    # Catalogue brand in Hinglish/Hindi -> verified results
    r_kat = svc.process_turn("Kitchora ke products dikhao", persist=False)
    assert r_kat.action == "answer"
    assert all(p.brand == "Kitchora" for p in r_kat.products)


def test_cross_language_followup_conversation(
    assistant_env: Tuple[AssistantService, CatalogueIndex],
) -> None:
    svc, _ = assistant_env
    cid = "C-MULTI-FOLLOWUP-TEST"

    # Turn 1 (Hinglish): Show bags
    t1 = svc.process_turn("Mujhe bags dikhao.", conversation_id=cid, reset_context=True, persist=True)
    assert t1.action == "answer"
    assert len(t1.products) >= 2
    pool_ids = {p.product_id for p in t1.products}
    expected_cheapest = min(t1.products, key=lambda p: (p.price_inr, p.product_id))

    # Turn 2 (Hindi Devanagari): Cheapest among them
    t2 = svc.process_turn("इनमें सबसे सस्ता कौन सा है?", conversation_id=cid, persist=True)
    assert t2.action == "answer"
    assert len(t2.cited_product_ids) == 1
    assert t2.cited_product_ids[0] in pool_ids
    assert t2.cited_product_ids[0] == expected_cheapest.product_id
    assert _has_devanagari(t2.answer_text)

    # Turn 3 (English): Ask warranty about "it"
    t3 = svc.process_turn("Does it have warranty?", conversation_id=cid, persist=True)
    assert t3.action == "answer"
    assert t3.cited_product_ids == [expected_cheapest.product_id]
    assert "3.1" in t3.cited_policy_sections

    # Turn 4 (Hindi): Ask price about "इस प्रोडक्ट"
    t4 = svc.process_turn("इस प्रोडक्ट की कीमत कितनी है?", conversation_id=cid, persist=True)
    assert t4.action == "answer"
    assert t4.cited_product_ids == [expected_cheapest.product_id]
    assert f"₹{expected_cheapest.price_inr:,}" in t4.answer_text
    assert _has_devanagari(t4.answer_text)
