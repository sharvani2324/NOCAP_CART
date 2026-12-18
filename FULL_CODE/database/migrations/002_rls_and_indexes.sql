-- ============================================================================
-- NOCAP CART — Migration 002: Performance Indexes & Row Level Security
-- ============================================================================

-- Product discovery & filtering indexes
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
CREATE INDEX IF NOT EXISTS idx_products_sub_category ON products(sub_category);
CREATE INDEX IF NOT EXISTS idx_products_brand ON products(brand);
CREATE INDEX IF NOT EXISTS idx_products_price ON products(price_inr);
CREATE INDEX IF NOT EXISTS idx_products_stock ON products(stock_status);
CREATE INDEX IF NOT EXISTS idx_products_attributes_gin ON products USING GIN (attributes);
CREATE INDEX IF NOT EXISTS idx_products_fts_gin ON products USING GIN (
    to_tsvector('english', coalesce(title, '') || ' ' || coalesce(brand, '') || ' ' || coalesce(sub_category, ''))
);

-- Conversation & evaluation indexes
CREATE INDEX IF NOT EXISTS idx_messages_conv_created ON messages(conversation_id, created_at);
CREATE INDEX IF NOT EXISTS idx_comparisons_conv ON comparisons(conversation_id);
CREATE INDEX IF NOT EXISTS idx_eval_results_run ON evaluation_results(run_id);

-- Row Level Security (protects public anon PostgREST surface; backend uses DATABASE_URL / service role)
ALTER TABLE products ENABLE ROW LEVEL SECURITY;
ALTER TABLE policy_sections ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE comparisons ENABLE ROW LEVEL SECURITY;
ALTER TABLE evaluation_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE evaluation_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback ENABLE ROW LEVEL SECURITY;

-- Public read-only access for catalogue & policy reference tables (no anon writes)
DROP POLICY IF EXISTS products_public_read ON products;
CREATE POLICY products_public_read ON products
    FOR SELECT USING (true);

DROP POLICY IF EXISTS policy_sections_public_read ON policy_sections;
CREATE POLICY policy_sections_public_read ON policy_sections
    FOR SELECT USING (true);
