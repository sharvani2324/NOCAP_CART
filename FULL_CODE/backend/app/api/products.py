"""Product Discovery & Catalogue Lookup API routes."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from app.retrieval.catalogue_loader import CatalogueIndex
from app.retrieval.product_search import ProductSearchEngine
from app.schemas import ProductOut, ProductSearchRequest, ProductSearchResponse
from app.verification.trust_explainer import (
    build_match_explanation,
    build_verification_summary,
    collect_requested_attr_keys,
)

router = APIRouter(prefix="/api/products", tags=["products"])


def _get_search_engine(request: Request) -> ProductSearchEngine:
    """Reuse the startup-indexed shared ProductSearchEngine singleton."""
    assistant = getattr(request.app.state, "assistant", None)
    if assistant is not None and getattr(assistant, "search_engine", None) is not None:
        return assistant.search_engine
    cached = getattr(request.app.state, "search_engine", None)
    if cached is None:
        cached = ProductSearchEngine(request.app.state.catalogue)
        request.app.state.search_engine = cached
    return cached


@router.get("/meta/facets")
def get_catalogue_facets(
    request: Request,
    query: str = "",
    category: Optional[str] = None,
    sub_category: Optional[str] = None,
    brand: Optional[str] = None,
    min_price: Optional[int] = Query(default=None, ge=0),
    max_price: Optional[int] = Query(default=None, ge=0),
    stock_status: Optional[str] = None,
    in_stock_only: bool = False,
    material: Optional[str] = None,
    colour: Optional[str] = None,
    size: Optional[str] = None,
) -> dict:
    engine = _get_search_engine(request)
    _, _, facets = engine.browse_with_facets(
        query=query,
        category=category,
        sub_category=sub_category,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        stock_status=stock_status,
        in_stock_only=in_stock_only,
        material=material,
        colour=colour,
        size=size,
        limit=1,
        offset=0,
    )
    return facets


@router.get("", response_model=ProductSearchResponse)
def list_products(
    request: Request,
    query: str = "",
    category: Optional[str] = None,
    sub_category: Optional[str] = None,
    brand: Optional[str] = None,
    min_price: Optional[int] = Query(default=None, ge=0),
    max_price: Optional[int] = Query(default=None, ge=0),
    stock_status: Optional[str] = None,
    in_stock_only: bool = False,
    material: Optional[str] = None,
    colour: Optional[str] = None,
    size: Optional[str] = None,
    sort_by: str = "relevance",
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ProductSearchResponse:
    engine = _get_search_engine(request)
    total, items, facets = engine.browse_with_facets(
        query=query,
        category=category,
        sub_category=sub_category,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        stock_status=stock_status,
        in_stock_only=in_stock_only,
        material=material,
        colour=colour,
        size=size,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )
    applied = {
        "query": query,
        "category": category,
        "sub_category": sub_category,
        "brand": brand,
        "min_price": min_price,
        "max_price": max_price,
        "stock_status": stock_status,
        "in_stock_only": in_stock_only,
        "material": material,
        "colour": colour,
        "size": size,
        "sort_by": sort_by,
    }
    parsed_q = QueryParser(cat).parse(query) if query.strip() else None
    req_keys = collect_requested_attr_keys(parsed_q)
    for k in ("material", "colour", "size"):
        if applied.get(k) and k not in req_keys:
            req_keys.append(k)

    out_items = [
        CatalogueIndex.to_product_out(
            p,
            verification=build_verification_summary(p, requested_keys=req_keys),
            match_explanation=build_match_explanation(p, parsed=parsed_q, applied_filters=applied),
        )
        for p in items
    ]
    return ProductSearchResponse(
        total=total,
        items=out_items,
        applied_filters=applied,
        facets=facets,
    )


@router.post("/search", response_model=ProductSearchResponse)
def search_products(payload: ProductSearchRequest, request: Request) -> ProductSearchResponse:
    engine = _get_search_engine(request)
    total, items, facets = engine.browse_with_facets(
        query=payload.query,
        category=payload.category,
        sub_category=payload.sub_category,
        brand=payload.brand,
        min_price=payload.min_price,
        max_price=payload.max_price,
        stock_status=payload.stock_status,
        in_stock_only=payload.in_stock_only,
        material=payload.material,
        colour=payload.colour,
        size=payload.size,
        attributes=payload.attributes,
        sort_by=payload.sort_by,
        limit=payload.limit,
        offset=payload.offset,
    )
    applied = payload.model_dump(exclude={"limit", "offset"})
    parsed_q = engine.parse_query_cached(payload.query) if payload.query.strip() else None
    req_keys = collect_requested_attr_keys(parsed_q)
    for k in ("material", "colour", "size"):
        if applied.get(k) and k not in req_keys:
            req_keys.append(k)

    out_items = [
        CatalogueIndex.to_product_out(
            p,
            verification=build_verification_summary(p, requested_keys=req_keys),
            match_explanation=build_match_explanation(p, parsed=parsed_q, applied_filters=applied),
        )
        for p in items
    ]
    return ProductSearchResponse(
        total=total,
        items=out_items,
        applied_filters=applied,
        facets=facets,
    )


@router.get("/{product_id}", response_model=ProductOut)
def get_product_detail(product_id: str, request: Request) -> ProductOut:
    cat: CatalogueIndex = request.app.state.catalogue
    prod = cat.by_id.get(product_id)
    if not prod:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found in catalogue.")
    return CatalogueIndex.to_product_out(prod, verification=build_verification_summary(prod))
