"""Product Comparison API route."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.schemas import CompareRequest, CompareResponse
from app.verification.comparator import ProductComparator

router = APIRouter(prefix="/api", tags=["compare"])


@router.post("/compare", response_model=CompareResponse)
def compare_products(payload: CompareRequest, request: Request) -> CompareResponse:
    cat = request.app.state.catalogue
    repo = request.app.state.repository
    missing = [pid for pid in payload.product_ids if pid not in cat.by_id]
    if missing:
        raise HTTPException(status_code=404, detail=f"Unknown product_id(s): {', '.join(missing)}")

    comp = ProductComparator(cat)
    res = comp.compare(payload.product_ids, priority_query=payload.priority_query)
    repo.save_comparison(res.model_dump(), conversation_id=payload.conversation_id)
    return res
