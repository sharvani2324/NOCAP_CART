"""Policy digest must faithfully condense (never change) the official policy.md."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.retrieval.policy_loader import PolicyIndex
from app.services.policy_digest import CATEGORIES, DIGEST, build_categories, verify_digest
from app.services.policy_service import PolicyService


@pytest.fixture(scope="module")
def policy():
    data_dir = get_settings().resolve_data_dir()
    assert data_dir is not None
    return PolicyIndex.from_markdown(data_dir / "policy.md")


@pytest.fixture(scope="module")
def svc(policy):
    return PolicyService(policy)


def test_digest_consistent_with_official_policy(policy):
    assert verify_digest(policy.subsections) == []
    assert set(DIGEST) == {r["section_id"] for r in policy.subsections}
    assert len(policy.subsections) == 30


def test_full_official_policy_still_available_to_backend(policy):
    # Retrieval/verification keep the complete, unmodified clause text.
    assert "30 days of delivery" in policy.by_id["1.1"]["content"]
    assert "₹10,000" in policy.by_id["4.2"]["content"]
    assert {10000.0, 499.0, 49.0} <= policy.policy_amounts


def test_all_ten_topics_cover_every_subsection_once(policy):
    cats = build_categories(policy.subsections)
    assert len(cats) == len(CATEGORIES) == 10
    ids = [s["section_id"] for c in cats for s in c["sections"]]
    assert sorted(ids) == sorted(r["section_id"] for r in policy.subsections)
    assert len(ids) == len(set(ids))


def test_answer_retrieves_only_relevant_clause_and_is_short(svc):
    r = svc.answer_policy("COD kitne tak ke order pe hota hai?")
    assert r.action == "answer"
    assert r.cited_policy_sections == ["4.2"]
    assert "₹10,000" in r.answer_text and "no extra fee" in r.answer_text.lower()
    assert "Returns are free" not in r.answer_text
    assert len(r.answer_text) < 500


def test_exceptions_and_conditions_preserved(svc):
    r = svc.answer_policy("earbuds ki seal khol di, return ho jayega?")
    assert r.cited_policy_sections == ["6.2"]
    assert "hygiene seal" in r.answer_text
    assert "damaged, defective or wrong" in r.answer_text

    r = svc.answer_policy("What is the return policy?")
    assert r.cited_policy_sections == ["1.1"]
    assert "30 days" in r.answer_text and "Section 6" in r.answer_text


def test_cod_refund_focus_shows_cod_branch_only(svc):
    r = svc.answer_policy("maine COD kiya tha toh refund kaise milega")
    assert r.cited_policy_sections == ["1.5"]
    assert "bank account or UPI ID" in r.answer_text
    assert "original payment method" not in r.answer_text


def test_unknown_policy_topics_say_not_specified(svc):
    for q in ("saffron coins ya loyalty points kaise milte hai", "credit card pe EMI milega?", "gift wrap karke bhej sakte ho?"):
        r = svc.answer_policy(q)
        assert r.action == "refuse"
        assert "not specified in the official policy" in r.answer_text.lower()
        assert r.cited_policy_sections == []
