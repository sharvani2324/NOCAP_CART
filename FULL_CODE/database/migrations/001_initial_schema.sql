-- ============================================================================
-- NOCAP CART — Migration 001: Core Relational & JSONB Schema for Supabase
-- Grounded against R3_Grounded_Shopping_Assistant official data dictionary
-- ============================================================================

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 1. Products (validated representation of data/catalogue.csv — 5,000 rows)
CREATE TABLE IF NOT EXISTS products (
    id BIGSERIAL PRIMARY KEY,
    product_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    brand TEXT NOT NULL,
    category TEXT NOT NULL,
    sub_category TEXT NOT NULL,
    description TEXT NOT NULL,
    price_inr INTEGER NOT NULL CHECK (price_inr >= 0),
    mrp_inr INTEGER NOT NULL CHECK (mrp_inr >= price_inr),
    stock_status TEXT NOT NULL CHECK (stock_status IN ('in_stock', 'low_stock', 'out_of_stock')),
    rating NUMERIC(3, 1) NULL CHECK (rating IS NULL OR (rating >= 1.0 AND rating <= 5.0)),
    review_count INTEGER NOT NULL DEFAULT 0 CHECK (review_count >= 0),
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    retailer_url TEXT NULL,
    source_snapshot_date DATE NOT NULL DEFAULT DATE '2026-10-01',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_product_id_format CHECK (product_id ~ '^SKU-[A-Z0-9]+$')
);

-- 2. Store policy sections (parsed from data/policy.md — 8 sections / 30 subsections)
CREATE TABLE IF NOT EXISTS policy_sections (
    id BIGSERIAL PRIMARY KEY,
    section_id TEXT NOT NULL UNIQUE,
    parent_section_id TEXT NULL,
    section_name TEXT NOT NULL,
    subsection_name TEXT NULL,
    content TEXT NOT NULL,
    source_reference TEXT NOT NULL DEFAULT 'data/policy.md',
    effective_date DATE NOT NULL DEFAULT DATE '2026-10-01',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Conversations
CREATE TABLE IF NOT EXISTS conversations (
    id BIGSERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL UNIQUE,
    title TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Messages (persists user turns + assistant grounded responses & evidence)
CREATE TABLE IF NOT EXISTS messages (
    id BIGSERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
    turn_number INTEGER NOT NULL DEFAULT 1,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    message_text TEXT NOT NULL,
    action TEXT NULL CHECK (action IS NULL OR action IN ('answer', 'clarify', 'refuse')),
    cited_product_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    cited_policy_sections JSONB NOT NULL DEFAULT '[]'::jsonb,
    stated_prices JSONB NOT NULL DEFAULT '[]'::jsonb,
    stated_facts JSONB NOT NULL DEFAULT '[]'::jsonb,
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    clarification_options JSONB NOT NULL DEFAULT '[]'::jsonb,
    latency_ms NUMERIC(10, 2) NULL,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Multi-turn Conversation State (requirements, selected variant, clarification state)
CREATE TABLE IF NOT EXISTS conversation_state (
    conversation_id TEXT PRIMARY KEY REFERENCES conversations(conversation_id) ON DELETE CASCADE,
    active_category TEXT NULL,
    active_sub_category TEXT NULL,
    active_brand TEXT NULL,
    budget_max INTEGER NULL,
    budget_min INTEGER NULL,
    required_attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    optional_preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
    selected_product_id TEXT NULL REFERENCES products(product_id) ON DELETE SET NULL,
    clarification_state JSONB NOT NULL DEFAULT '{}'::jsonb,
    active_product_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    active_comparison_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Product Comparisons
CREATE TABLE IF NOT EXISTS comparisons (
    id BIGSERIAL PRIMARY KEY,
    comparison_id TEXT NOT NULL UNIQUE,
    conversation_id TEXT NULL REFERENCES conversations(conversation_id) ON DELETE SET NULL,
    product_ids JSONB NOT NULL,
    comparison_data JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Official Evaluation Runs (from R3 evaluate.py)
CREATE TABLE IF NOT EXISTS evaluation_runs (
    id BIGSERIAL PRIMARY KEY,
    run_id TEXT NOT NULL UNIQUE,
    dataset_split TEXT NOT NULL DEFAULT 'dev',
    model_mode TEXT NOT NULL,
    primary_score NUMERIC(8, 6) NOT NULL,
    action_accuracy NUMERIC(6, 4) NOT NULL,
    grounded_rate NUMERIC(6, 4) NOT NULL,
    mean_helpfulness NUMERIC(6, 4) NOT NULL,
    hallucinated_prices_total INTEGER NOT NULL DEFAULT 0,
    refusal_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    clarify_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    answer_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    confusion_matrix JSONB NOT NULL DEFAULT '{}'::jsonb,
    score_by_question_type JSONB NOT NULL DEFAULT '{}'::jsonb,
    latency_stats JSONB NOT NULL DEFAULT '{}'::jsonb,
    token_stats JSONB NOT NULL DEFAULT '{}'::jsonb,
    n_questions INTEGER NOT NULL,
    full_report JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Official Evaluation Per-Question Details
CREATE TABLE IF NOT EXISTS evaluation_results (
    id BIGSERIAL PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES evaluation_runs(run_id) ON DELETE CASCADE,
    question_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    expected_action TEXT NOT NULL,
    predicted_action TEXT NULL,
    question_type TEXT NOT NULL,
    action_correct NUMERIC(4, 2) NOT NULL,
    grounded INTEGER NOT NULL,
    helpful NUMERIC(8, 6) NOT NULL,
    hallucinated_prices INTEGER NOT NULL DEFAULT 0,
    score NUMERIC(8, 6) NOT NULL,
    latency_ms NUMERIC(10, 2) NOT NULL DEFAULT 0,
    issues JSONB NOT NULL DEFAULT '[]'::jsonb,
    prediction_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. Optional Grounded User Feedback
CREATE TABLE IF NOT EXISTS feedback (
    id BIGSERIAL PRIMARY KEY,
    conversation_id TEXT NULL REFERENCES conversations(conversation_id) ON DELETE SET NULL,
    message_id BIGINT NULL REFERENCES messages(id) ON DELETE SET NULL,
    rating_helpful BOOLEAN NOT NULL,
    comment TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
