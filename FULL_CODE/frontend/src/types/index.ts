export type ActionType = 'answer' | 'clarify' | 'refuse'
export type QuestionKind = 'product' | 'policy' | 'mixed'

export type TrustLabel =
  | 'Catalogue Verified'
  | 'Policy Verified'
  | 'Needs Clarification'
  | 'Information Unavailable'

export type AppView =
  | 'landing'
  | 'chat'
  | 'discover'
  | 'compare'

export interface VerificationCheckItem {
  key: string
  label: string
  status: 'verified' | 'unavailable' | string
  value?: string | null
}

export interface ProductVerification {
  label: string
  verified_count: number
  unavailable_count: number
  total_count: number
  summary: string
  checks: VerificationCheckItem[]
}

export interface MatchExplanation {
  matched_reasons: Array<{ requirement: string; status: string; detail: string }>
  unverified_requirements: Array<{ requirement: string; detail: string }>
}

export interface PolicyProof {
  topic: string
  section_id?: string | null
  verified_answer: string
  conditions: string[]
  source: string
  availability_status: 'Verified in Official Policy' | 'Information Not Available' | string
}

export interface Product {
  product_id: string | null
  title: string
  brand: string
  category: string
  sub_category: string
  description: string
  price_inr: number
  mrp_inr: number
  discount_inr: number
  discount_percent: number
  stock_status: 'in_stock' | 'low_stock' | 'out_of_stock' | string
  rating: number | null
  review_count: number
  attributes: Record<string, unknown>
  retailer_url: string | null
  verification?: ProductVerification | null
  match_explanation?: MatchExplanation | null
}

export interface FacetOption {
  value: string
  count: number
}

export interface CatalogueFacets {
  total_products: number
  categories: string[]
  sub_categories: string[]
  brands: string[]
  colours: string[]
  materials: string[]
  sizes: string[]
  category_options?: FacetOption[]
  sub_category_options?: FacetOption[]
  brand_options?: FacetOption[]
  material_options?: FacetOption[]
  colour_options?: FacetOption[]
  size_options?: FacetOption[]
  price_min: number
  price_max: number
  global_price_min?: number
  global_price_max?: number
}

export interface ProductSearchResponse {
  total: number
  items: Product[]
  applied_filters: Record<string, unknown>
  facets: Partial<CatalogueFacets>
}

export interface StatedPrice {
  product_id: string
  price_inr: number
}

export interface StatedFact {
  product_id: string
  field: string
  value: unknown
}

export interface ClarificationOption {
  product_id: string
  title: string
  brand: string
  price_inr: number
  stock_status: string
  key_diff: string
}

export interface PolicySection {
  section_id: string
  parent_section_id?: string | null
  section_name: string
  subsection_name?: string | null
  content?: string
  source_reference?: string
  /** Official wording with markdown markers removed (shown under "Official wording"). */
  official_text?: string
  /** Customer-facing condensed view (never adds rules). */
  summary?: string | null
  key_points?: string[]
  important?: string[]
  category_id?: string | null
  category_name?: string | null
}

export interface PolicyCategory {
  id: string
  name: string
  description: string
  sections: PolicySection[]
}

export interface PolicyCategoriesResponse {
  categories: PolicyCategory[]
  total_sections: number
  source: string
}

export interface EvidenceBundle {
  trust_label: TrustLabel
  evidence_status?: 'verified' | 'partially_verified' | 'not_verified' | string
  evidence_findings?: {
    evidence_status: string
    product_id?: string | null
    fields_searched: string[]
    verified_evidence: string[]
    related_clues: string[]
    unavailable_details: string[]
    summary: string
  } | null
  question_kind?: QuestionKind
  detected_topics?: string[]
  verification_status: string
  matched_count: number
  parsed_constraints: Record<string, unknown>
  cited_products: Product[]
  policy_records: Array<{
    section_id: string
    section_name: string
    subsection_name?: string | null
    content: string
    official_text?: string
  }>
  stated_facts: StatedFact[]
  stated_prices: StatedPrice[]
  policy_proofs?: PolicyProof[]
  notes: string[]
}

export interface ConversationState {
  conversation_id: string
  active_category?: string | null
  active_sub_category?: string | null
  active_brand?: string | null
  budget_max?: number | null
  budget_min?: number | null
  required_attributes: Record<string, unknown>
  optional_preferences: Record<string, unknown>
  selected_product_id?: string | null
  clarification_state: Record<string, unknown>
  active_product_ids: string[]
  active_comparison_ids: string[]
}

export interface ChatResponse {
  conversation_id: string
  turn_number: number
  action: ActionType
  question_kind?: QuestionKind
  answer_text: string
  cited_product_ids: string[]
  cited_policy_sections: string[]
  stated_prices: StatedPrice[]
  stated_facts: StatedFact[]
  products: Product[]
  clarification_options: ClarificationOption[]
  evidence: EvidenceBundle
  state: ConversationState
  latency_ms: number
  tokens_in: number
  tokens_out: number
}

export interface ChatMessageItem {
  id: string
  role: 'user' | 'assistant'
  text: string
  created_at?: string
  response?: ChatResponse
}

export interface ConversationSummary {
  conversation_id: string
  title: string
  created_at?: string | null
  updated_at?: string | null
  message_count: number
}

export interface ComparisonRow {
  field: string
  label: string
  values: Record<string, unknown>
  all_known: boolean
  values_differ: boolean
}

export interface CompareResponse {
  comparison_id: string
  products: Product[]
  rows: ComparisonRow[]
  summary_points: string[]
  comparison_intelligence?: string[]
  unverified_specs?: Array<{
    field: string
    label: string
    missing_product_ids: string[]
    note: string
  }>
  priority_recommendation?: {
    priority_query: string
    extracted_priorities: string[]
    best_match_product_ids: string[]
    explanation: string
    verified_reasons: string[]
    unavailable_notes: string[]
  } | null
  evidence_note: string
}

export interface PolicyQueryResponse {
  action: ActionType
  answer_text: string
  cited_policy_sections: string[]
  sections: PolicySection[]
  evidence_note: string
  latency_ms: number
}

export interface SystemHealth {
  status: string
  checked_at?: string
  app: string
  environment: string
  catalogue_loaded: number
  catalogue_source: string
  policy_sections_loaded: number
  database: {
    status?: 'Connected' | 'Disconnected' | string
    supabase_configured: boolean
    supabase_connected: boolean
    supabase_api_reachable?: boolean
    supabase_api_note?: string | null
    database_backend: string
    connection_mode?: string
    ssl_active?: boolean
    schema_ready?: boolean
    conversations_ready?: boolean
    tables?: string[]
    products_count?: number
    policy_sections_count?: number
    schema_note?: string | null
    error?: string | null
  }
  retrieval?: {
    catalogue: {
      status: 'Operational' | 'Unavailable' | string
      products_count: number
      categories_count: number
      source: string
      error?: string | null
    }
    policy: {
      status: 'Operational' | 'Unavailable' | string
      subsections_count: number
      error?: string | null
    }
  }
  models: {
    status?: 'Operational' | 'Not Configured' | 'Unavailable' | string
    provider?: string
    runtime_mode?: string
    reason?: string
    mode: string
    enable_local_models: boolean
    optional_models_detected?: boolean
    optional_llm_status?: string
    optional_embedding_status?: string
    llm_active: boolean
    embedding_active: boolean
    pipeline_verified?: boolean
    retrieval_engine: string
  }
}
