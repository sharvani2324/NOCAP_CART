"""Store Policy API routes (customer-facing digest + grounded Q&A over the full official policy)."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Request

from app.schemas import (
    PolicyCategoriesResponse,
    PolicyCategoryOut,
    PolicyQueryRequest,
    PolicyQueryResponse,
    PolicySectionOut,
)
from app.services.policy_digest import render_section
from app.services.policy_service import PolicyService

router = APIRouter(prefix="/api/policies", tags=["policies"])


@router.get("", response_model=List[PolicySectionOut])
def list_policies(request: Request) -> List[PolicySectionOut]:
    policy = request.app.state.policy
    return [PolicySectionOut(**render_section(r)) for r in policy.subsections]


@router.get("/categories", response_model=PolicyCategoriesResponse)
def policy_categories(request: Request) -> PolicyCategoriesResponse:
    """Topic-grouped, concise view. The complete official text remains in each section's `content`/`official_text`."""
    policy = request.app.state.policy
    cats = PolicyService(policy).categories()
    return PolicyCategoriesResponse(
        categories=[PolicyCategoryOut(**c) for c in cats],
        total_sections=len(policy.subsections),
        source=policy.source_name,
    )


@router.post("/query", response_model=PolicyQueryResponse)
def query_policy(payload: PolicyQueryRequest, request: Request) -> PolicyQueryResponse:
    svc = PolicyService(request.app.state.policy)
    return svc.answer_policy(payload.query.strip())
