# NOCAP CART

**No Cap. Just Verified Shopping.**
*Shop Smarter. Know What's True.*

**Track:** RT-03 — The Conversational Shopping Assistant That Doesn't Lie (Saffron Retail Group Synthetic Catalogue)

---

## 1. Problem Statement & Explanation

Online retail chatbots frequently hallucinate product names, invent prices, guess unavailable specifications, or misstate store return policies. In retail, a fabricated price or false specification claim creates immediate legal and customer-trust liability.

**NOCAP CART** is a grounded, full-stack conversational product-discovery assistant built strictly over the official Saffron Retail Group catalogue (`5,000` products across `10` categories and `91` sub-categories) and official store policy (`8` sections / `30` subsections). Every factual claim carries a verifiable product ID (`SKU-...`) or policy subsection citation (`1.1`–`8.1`), missing attributes are treated strictly as **unknown** (never converted to `false`), ambiguous single-product requests trigger deterministic clarification, and unverifiable queries receive honest refusals.

---

## 2. Proposed Solution & Key Features

1. **Zero-Hallucination Grounded Retrieval & Evidence Engine**: Deterministic Python retrieval, filtering, comparison, and post-generation `EvidenceValidator` currency/fact checks guarantee `0` hallucinated prices.
2. **Strict Answer / Clarify / Refuse Classifier**:
   - **`answer`**: Verified catalogue match, policy clause, comparison, superlative, or shared-value variant lookup.
   - **`clarify`**: Triggered *only* when the user refers to one product, `>= 2` catalogue items match, and those matches *differ* on the requested attribute (price, stock status, or specification).
   - **`refuse`**: Out-of-catalogue categories/brands, missing/unknown attributes, or undocumented policy gaps.
3. **Attribute Engine (158 Keys, Missing = Unknown)**: Covers all documented attribute keys across all 10 categories without ever equating `NULL`/missing to `false` (with explicit Policy §3.1 support for absent `warranty_months`).
4. **Multi-Turn Conversation Memory**: Carries over category, budget, material, colour, measurement constraints, selected product SKUs, and clarification candidate pools across turns.
5. **Hinglish & Typo Normalization**: Handles code-mixed Hinglish queries (`"kitne ke hai"`, `"600 ke andar"`, `"sabse sasta"`, `"ghar pe dho sakte hai?"`) and split/misspelt brand & product-line names (`"herbiqe"`, `"krida"`, `"ghumo"`, `"kalamkar"`).
6. **Full-Stack Integration & Official Evaluation**: React + Vite + Tailwind frontend (`#2E3A2F`, `#6B7F5B`, `#D9C9B2`, `#C96F4F`, `#F8F6EE`), FastAPI backend, Supabase PostgreSQL persistence, and live integration with the unmodified official `evaluate.py`.

---

## 3. System Architecture

```
React + Vite Frontend (Render Static Site)
        │  HTTPS / REST JSON
        ▼
FastAPI Backend (Render Web Service)
  ├── QueryParser (English/Hinglish constraints, fuzzy brand/line repair, OOC guard)
  ├── ConversationMemoryManager (multi-turn state, clarification resolution)
  ├── ProductSearchEngine (hybrid TF-IDF word + char n-gram + structured filters)
  ├── AttributeEngine (158 keys, strict missing = unknown invariant)
  ├── PolicyService (30 subsections + policy gap detector)
  ├── ActionClassifier (deterministic answer / clarify / refuse)
  ├── ProductComparator (deterministic side-by-side field comparison)
  ├── EvidenceValidator (currency regex & stated_facts ground-truth audit)
  └── EvaluatorBridge (subprocesses unmodified R3 evaluate.py)
        │  psycopg3 / SQL
        ▼
Supabase PostgreSQL (9 tables, GIN/B-tree indexes, Row Level Security)
```

---

## 4. Technology Stack

- **Frontend:** React 18, TypeScript, Vite 6, Tailwind CSS, Lucide Icons
- **Backend:** Python 3.12, FastAPI, Pydantic v2, Pandas, NumPy, scikit-learn, RapidFuzz, psycopg 3
- **Database:** Supabase PostgreSQL (`JSONB` attributes, full-text GIN index, RLS)
- **Evaluation:** Official R3 `evaluate.py` (unmodified) + `pytest`
- **Deployment:** GitHub + Render (Web Service + Static Site) + Supabase

---

## 5. Dataset & Catalogue Integration

Verified from the official RT-03 pack (`R3_Grounded_Shopping_Assistant/data/`):
- **`catalogue.csv` / `catalogue.jsonl`:** `5,000` synthetic products (`SKU-XXXXXXXX` IDs), `12` columns (`product_id`, `title`, `brand`, `category`, `sub_category`, `description`, `attributes`, `price_inr`, `mrp_inr`, `stock_status`, `rating`, `review_count`).
  - `rating` is `NULL`/empty in `366` rows where `review_count == 0`.
  - `attributes` contains `158` distinct keys across `10` categories and `51` synthetic brands.
  - `retailer_url` is absent from the source catalogue and never invented (`NULL`).
- **`policy.md`:** `8` sections (`1`–`8`), `30` subsections (`1.1`–`8.1`), effective `1 October 2026`.
- **`questions_dev.csv` & `questions_dev_truth.jsonl`:** `40` practice questions (`38` conversations, `2` multi-turn).
- **`questions_test.csv`:** `150` test questions (`137` conversations, `8` multi-turn across `21` turns).
- **Models (`MODELS.md` / `download_models.py`):** Recommended Apache-2.0 offline models (`all-MiniLM-L6-v2` ~92 MB, `Qwen2.5-1.5B-Instruct-GGUF` ~1.12 GB). NOCAP CART uses deterministic hybrid TF-IDF + RapidFuzz retrieval by default (`0` LLM tokens, ~16 ms mean latency, Render 512 MB RAM safe) and includes `LocalModelAdapter` for optional local offline GGUF/embedding activation (`ENABLE_LOCAL_MODELS=true`).

---

## 6. Project Structure

```
NOCAP/
├── .gitignore
├── README.md
├── submission/
│   └── R3_predictions.jsonl          # 150 validated test predictions
└── FULL_CODE/
    ├── .env.example
    ├── render.yaml
    ├── backend/
    │   ├── requirements.txt
    │   └── app/
    │       ├── main.py
    │       ├── api/                  # health, products, chat, compare, policies, conversations, evaluation
    │       ├── core/                 # settings & logging
    │       ├── database/             # connection.py & repository.py (Supabase Postgres + local fallback)
    │       ├── retrieval/            # catalogue_loader.py, policy_loader.py, attribute_engine.py, query_parser.py, product_search.py
    │       ├── verification/         # action_classifier.py, evidence_validator.py, comparator.py
    │       ├── conversation/         # memory.py
    │       ├── services/             # assistant_service.py, policy_service.py, llm_adapter.py
    │       └── evaluation/           # evaluator_bridge.py, submission_generator.py
    ├── frontend/
    │   ├── package.json
    │   └── src/
    │       ├── components/           # BrandLogo, Sidebar, EvidencePanel, TrustBadge, VoiceInputButton
    │       ├── pages/                # Landing, Chat, Discovery, Comparison, Policy, Evaluation, Settings
    │       ├── products/             # ProductCard, ProductDetailModal
    │       ├── context/AppContext.tsx
    │       └── services/api.ts
    ├── database/
    │   ├── migrations/
    │   │   ├── 001_initial_schema.sql
    │   │   └── 002_rls_and_indexes.sql
    │   ├── setup_database.py
    │   ├── import_catalogue.py
    │   └── DATABASE_SETUP.md
    ├── scripts/
    │   └── generate_submission.py
    └── tests/
        ├── test_trust_engine.py
        └── test_api_integration.py
```

---

## 7. Backend API Endpoints

- `GET /health` — Backend, catalogue, policy, model mode, and live Supabase health
- `GET /api/settings` — Non-secret configuration status
- `GET /api/products/meta/facets` — Categories, subcategories, brands, materials, colours, price bounds
- `GET /api/products` / `POST /api/products/search` — Structured catalogue filtering & sorting
- `GET /api/products/{product_id}` — Single verified product record
- `POST /api/chat` — Conversational assistant turn with evidence bundle & state persistence
- `POST /api/compare` — Deterministic multi-product attribute comparison
- `GET /api/policies` / `POST /api/policies/query` — Store policy browsing & grounded policy QA
- `GET /api/conversations` / `POST /api/conversations` / `GET /api/conversations/{id}` — Conversation persistence
- `GET /api/evaluation` / `GET /api/evaluation/{run_id}` / `POST /api/evaluation/run` — Official `evaluate.py` runner & history
- `POST /api/submission/generate` — Generates `submission/R3_predictions.jsonl`

---

## 8. Setup, Database, & Local Development

### Prerequisites
- Python `3.12+`, Node.js `20+`
- Official RT-03 pack placed in `R3_Grounded_Shopping_Assistant/` (or set `NOCAP_DATA_DIR`)

### 1. Environment Variables
Copy `FULL_CODE/.env.example` to `FULL_CODE/.env` and configure Supabase:
```ini
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_ANON_KEY=your-anon-key
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
DATABASE_URL=postgresql://postgres.your-project-ref:password@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require
```

### 2. Supabase Migrations & Catalogue Import
```bash
python FULL_CODE/database/setup_database.py
python FULL_CODE/database/import_catalogue.py --data-dir R3_Grounded_Shopping_Assistant/data
```
Detailed instructions: [`FULL_CODE/database/DATABASE_SETUP.md`](FULL_CODE/database/DATABASE_SETUP.md).

### 3. Run Backend Locally
```bash
cd FULL_CODE/backend
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 4. Run Frontend Locally
```bash
cd FULL_CODE/frontend
npm install
npm run dev
```

---

## 9. Testing, Official Evaluation & Submission Generation

Run automated unit + API integration tests:
```bash
pytest FULL_CODE/tests -v
```

Generate `submission/R3_predictions.jsonl` and run official dev validation:
```bash
python FULL_CODE/scripts/generate_submission.py
```

Run official `evaluate.py` directly on dev predictions:
```bash
python R3_Grounded_Shopping_Assistant/evaluate.py --submission dev_preds.jsonl --truth R3_Grounded_Shopping_Assistant/data/questions_dev_truth.jsonl --data-dir R3_Grounded_Shopping_Assistant/data --details
```

---

## 10. Deployment (GitHub + Render + Supabase)

`FULL_CODE/render.yaml` defines both Render services:
1. **Backend Web Service (`nocap-cart-api`)**:
   - Root Directory: `FULL_CODE/backend`
   - Build: `pip install -r requirements.txt`
   - Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, `FRONTEND_URL`, `CORS_ORIGINS`, `ALLOW_LOCAL_CATALOGUE_FALLBACK=false`.
2. **Frontend Static Site (`nocap-cart-web`)**:
   - Root Directory: `FULL_CODE/frontend`
   - Build: `npm install && npm run build`
   - Publish Directory: `dist`
   - Set `VITE_API_BASE_URL` to the deployed Render backend URL.

---

## 11. Security Practices & Limitations

- **Secrets Isolation:** `.env` files are gitignored; `SUPABASE_SERVICE_ROLE_KEY` and `DATABASE_URL` are backend-only and never exposed to React.
- **Row Level Security:** Enabled on all 9 Supabase tables; public anon access is restricted to read-only catalogue/policy views while backend mutations authenticate via PostgreSQL/service role.
- **Limitations:** Catalogue snapshot is static (`1 Oct 2026`); live payment/order APIs do not exist; offline local GGUF inference (`Qwen2.5-1.5B`) is optional and disabled by default on low-memory cloud containers.
