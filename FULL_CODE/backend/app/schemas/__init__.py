"""Domain models and API Pydantic schemas for NOCAP CART."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


ActionType = Literal["answer", "clarify", "refuse"]


class ProductOut(BaseModel):
    product_id: Optional[str] = None
    title: str
    brand: str
    category: str
    sub_category: str
    description: str
    price_inr: int
    mrp_inr: int
    discount_inr: int
    discount_percent: float
    stock_status: str
    rating: Optional[float] = None
    review_count: int = 0
    attributes: Dict[str, Any] = Field(default_factory=dict)
    retailer_url: Optional[str] = None
    verification: Optional[Dict[str, Any]] = None
    match_explanation: Optional[Dict[str, Any]] = None


class ProductSearchRequest(BaseModel):
    query: str = ""
    category: Optional[str] = None
    sub_category: Optional[str] = None
    brand: Optional[str] = None
    min_price: Optional[int] = Field(default=None, ge=0)
    max_price: Optional[int] = Field(default=None, ge=0)
    stock_status: Optional[str] = None
    in_stock_only: bool = False
    material: Optional[str] = None
    colour: Optional[str] = None
    size: Optional[str] = None
    attributes: Dict[str, Any] = Field(default_factory=dict)
    sort_by: Literal["relevance", "price_asc", "price_desc", "rating_desc"] = "relevance"
    limit: int = Field(default=24, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class ProductSearchResponse(BaseModel):
    total: int
    items: List[ProductOut]
    applied_filters: Dict[str, Any] = Field(default_factory=dict)
    facets: Dict[str, Any] = Field(default_factory=dict)


class StatedPrice(BaseModel):
    product_id: str
    price_inr: int


class StatedFact(BaseModel):
    product_id: str
    field: str
    value: Any


class ClarificationOption(BaseModel):
    product_id: str
    title: str
    brand: str
    price_inr: int
    stock_status: str
    key_diff: str = ""


class EvidenceBundle(BaseModel):
    trust_label: Literal[
        "Catalogue Verified",
        "Policy Verified",
        "Needs Clarification",
        "Information Unavailable",
    ]
    evidence_status: Literal["verified", "partially_verified", "not_verified"] = "verified"
    evidence_findings: Optional[Dict[str, Any]] = None
    question_kind: Literal["product", "policy", "mixed"] = "product"
    detected_topics: List[str] = Field(default_factory=list)
    verification_status: str
    matched_count: int = 0
    parsed_constraints: Dict[str, Any] = Field(default_factory=dict)
    cited_products: List[ProductOut] = Field(default_factory=list)
    policy_records: List[Dict[str, Any]] = Field(default_factory=list)
    stated_facts: List[StatedFact] = Field(default_factory=list)
    stated_prices: List[StatedPrice] = Field(default_factory=list)
    policy_proofs: List[Dict[str, Any]] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    conversation_id: Optional[str] = None
    selected_product_id: Optional[str] = None
    context_product_ids: Optional[List[str]] = None
    context_query: Optional[str] = None
    reset_context: bool = False


class ConversationStateOut(BaseModel):
    conversation_id: str
    active_category: Optional[str] = None
    active_sub_category: Optional[str] = None
    active_brand: Optional[str] = None
    budget_max: Optional[int] = None
    budget_min: Optional[int] = None
    required_attributes: Dict[str, Any] = Field(default_factory=dict)
    optional_preferences: Dict[str, Any] = Field(default_factory=dict)
    selected_product_id: Optional[str] = None
    clarification_state: Dict[str, Any] = Field(default_factory=dict)
    active_product_ids: List[str] = Field(default_factory=list)
    active_comparison_ids: List[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    conversation_id: str
    turn_number: int
    action: ActionType
    question_kind: Literal["product", "policy", "mixed"] = "product"
    answer_text: str
    cited_product_ids: List[str] = Field(default_factory=list)
    cited_policy_sections: List[str] = Field(default_factory=list)
    stated_prices: List[StatedPrice] = Field(default_factory=list)
    stated_facts: List[StatedFact] = Field(default_factory=list)
    products: List[ProductOut] = Field(default_factory=list)
    clarification_options: List[ClarificationOption] = Field(default_factory=list)
    evidence: EvidenceBundle
    state: ConversationStateOut
    latency_ms: float
    tokens_in: int = 0
    tokens_out: int = 0


class CompareRequest(BaseModel):
    product_ids: List[str] = Field(..., min_length=2, max_length=6)
    conversation_id: Optional[str] = None
    priority_query: Optional[str] = None


class ComparisonRow(BaseModel):
    field: str
    label: str
    values: Dict[str, Any]
    all_known: bool
    values_differ: bool


class CompareResponse(BaseModel):
    comparison_id: str
    products: List[ProductOut]
    rows: List[ComparisonRow]
    summary_points: List[str]
    comparison_intelligence: List[str] = Field(default_factory=list)
    unverified_specs: List[Dict[str, Any]] = Field(default_factory=list)
    priority_recommendation: Optional[Dict[str, Any]] = None
    evidence_note: str


class PolicyQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)


class PolicySectionOut(BaseModel):
    section_id: str
    parent_section_id: Optional[str] = None
    section_name: str
    subsection_name: Optional[str] = None
    # Full official text, kept for backend retrieval / verification / evidence.
    content: str
    source_reference: str = "data/policy.md"
    # Customer-facing presentation (never adds rules; see services/policy_digest.py).
    official_text: str = ""
    summary: Optional[str] = None
    key_points: List[str] = Field(default_factory=list)
    important: List[str] = Field(default_factory=list)
    category_id: Optional[str] = None
    category_name: Optional[str] = None


class PolicyCategoryOut(BaseModel):
    id: str
    name: str
    description: str
    sections: List[PolicySectionOut]


class PolicyCategoriesResponse(BaseModel):
    categories: List[PolicyCategoryOut]
    total_sections: int
    source: str


class PolicyQueryResponse(BaseModel):
    action: ActionType
    answer_text: str
    cited_policy_sections: List[str]
    sections: List[PolicySectionOut]
    evidence_note: str
    latency_ms: float
