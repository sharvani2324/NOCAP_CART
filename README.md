# NOCAP CART

**No Cap. Just Verified Shopping.**  
*Shop smarter. Know what's true.*

| Project information | Details |
|---|---|
| Team ID | **ZE26R36** |
| Use Case ID | **RT-03 (R3)** |
| Problem | The Conversational Shopping Assistant That Doesn't Lie |
| Retailer | Saffron Retail Group (fictional, synthetic dataset) |
| GitHub | [NOCAP_CART](https://github.com/sharvani2324/NOCAP_CART) |
| Frontend deployment | [Netlify](https://cheery-babka-85ff0f.netlify.app) |
| Backend deployment | [Render](https://nocap-cart-api.onrender.com) (configured; live integration must be verified) |
| Submission file | `submission/R3_predictions.jsonl` |

## 1. Problem statement

Online retail assistants can invent prices, recommend products that are not in the store, guess missing specifications and misrepresent return or warranty policies. A plausible answer is not sufficient: the shopper must receive information supported by the retailer's actual catalogue and policy.

NOCAP CART is a full-stack, evidence-grounded shopping assistant. It retrieves relevant catalogue records and policy sections, verifies factual claims, keeps useful conversational context and chooses one of three actions: **answer**, **clarify** or **refuse**. The objective is accurate, helpful, auditable shopping assistance rather than unrestricted generation.

## 2. Proposed solution and key features

| Feature | Implementation |
|---|---|
| Grounded shopping assistant | Answers product and policy questions using the supplied catalogue and store policy. |
| Evidence panel and trust labels | Displays cited product IDs, policy excerpts, verification findings and applicable constraints. |
| Answer / clarify / refuse | Supports verified answers; asks for clarification when matching variants differ; refuses unsupported requests. |
| Product discovery | Search and structured filters for category, brand, budget, colour, material, size, stock and supported attributes. |
| Comparison | Compares catalogue-backed attributes, prices and availability across selected products. |
| Conversational memory | Carries product selections, constraints and clarification context across turns. |
| Multilingual input | English and Hindi/Hinglish normalization and fuzzy matching of brands and product terms. |
| AI voice navigation | Browser audio capture, voice activity detection, command classification and backend speech-to-text. |
| Retail policy intelligence | Retrieves return, shipping, warranty, payment and other policy clauses; identifies undocumented gaps. |
| Evaluation and prediction generator | Produces the required JSONL submission and integrates the supplied official evaluator for development checks. |

### Innovation

The solution separates retrieval from factual verification instead of trusting a chatbot's generated text. Hybrid textual search, structured attributes, policy retrieval, ambiguity detection, post-answer evidence validation and explicit trust labels work together. Missing values are treated as unknown rather than false. Optional local models do not replace the catalogue as the source of truth.

## 3. System architecture and workflow

```text
Shopper (text / voice)
          |
React + Vite user interface
          | HTTPS / REST JSON
FastAPI backend
          |
Normalization + query parsing + conversation context
          |
Hybrid catalogue retrieval (TF-IDF, RapidFuzz, structured filtering)
         / \
 Product attributes    Policy section retrieval
         \ /
Answer / Clarify / Refuse decision
          |
Evidence validation + citations + trust labels
          |
Response, product cards, comparisons and evidence panel
          |
In-memory repository (default) OR optional PostgreSQL persistence
```

1. Parse the user's intent, filters and relevant conversation context.
2. Retrieve matching records from the official catalogue or store policy.
3. Decide whether enough evidence exists to answer, whether clarification is required, or whether the request must be refused.
4. Construct a response with structured prices, facts, citations and evidence findings.
5. Return the result to the UI and update conversation context.

## 4. Technology stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Lucide React |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Retrieval | Pandas, NumPy, scikit-learn TF-IDF, RapidFuzz |
| Voice | Web Audio, browser mic capture, faster-whisper, voice activity detection |
| Persistence | Local in-memory repository by default; optional PostgreSQL via SQLAlchemy/psycopg |
| Local models | Optional MiniLM embeddings and a local GGUF model |
| Testing | pytest, official R3 validation and evaluation utilities |
| Deployment | GitHub, Netlify frontend, Render Python backend |

## 5. Dataset, provenance and model requirements

The organizer's official `R3_Grounded_Shopping_Assistant` pack contains 5,000 synthetic products across 10 categories, the store policy, 40 development questions and 150 test questions. The catalogue snapshot is static. It does not contain real customer data.

| File | Purpose |
|---|---|
| `data/catalogue.csv` | Authoritative product IDs, names, attributes, prices, ratings and availability |
| `data/policy.md` | Authoritative policy clauses and subsections |
| `data/questions_dev.csv`, `data/questions_dev_truth.jsonl` | Development and evaluation |
| `data/questions_test.csv` | 150 questions for the submission |
| `evaluate.py` | Organizer-supplied official evaluator |
| `MODELS.md`, `download_models.py` | Optional model documentation and download utility |

Place the organizer-provided pack at the top level of the extracted project, alongside `FULL_CODE/`. Alternatively, set `NOCAP_DATA_DIR` to the directory containing `catalogue.csv` and `policy.md`. The source-code submission deliberately excludes the official data and downloaded model binaries. The organizer-provided pack is necessary to reproduce the full demo and predictions.

The default text pipeline uses deterministic retrieval and does not require an external LLM API, paid key, Supabase project or downloaded LLM weights. Optional local models may be downloaded using the provided pack's `download_models.py` and instructions in `MODELS.md`. The optional adapter supports `ENABLE_LOCAL_MODELS=true`, `EMBEDDING_MODEL_PATH` and `LLM_MODEL_PATH`; its optional runtime packages (such as `sentence-transformers` and `llama-cpp-python`) must be installed separately. The faster-whisper voice engine may need to download its base speech model on first use; voice availability depends on the host, network, browser microphone permissions and compute resources. The core typed assistant works independently of voice.

## 6. Repository and submission structure

```text
ZE26R36_RT-03.zip
|-- README.md
|-- .gitignore
|-- FULL_CODE/
|   |-- .gitignore
|   |-- render.yaml
|   |-- backend/
|   |   |-- requirements.txt
|   |   |-- app/
|   |   |   |-- main.py
|   |   |   |-- api/
|   |   |   |-- core/
|   |   |   |-- database/
|   |   |   |-- retrieval/
|   |   |   |-- conversation/
|   |   |   |-- schemas/
|   |   |   |-- services/
|   |   |   |-- verification/
|   |   |   `-- evaluation/
|   |   `-- tests/
|   |-- frontend/
|   |   |-- package.json
|   |   |-- package-lock.json
|   |   |-- public/
|   |   `-- src/
|   |-- database/           # optional schema, migrations, import tools
|   |-- scripts/            # prediction generation
|   `-- tests/              # integration and grounding tests
`-- submission/
    `-- R3_predictions.jsonl
```

## 7. Run locally (recommended for judges)

### Prerequisites

- Python 3.12+ and Node.js 20+ with npm.
- Organizer-provided R3 pack in the project root as described above.
- Two terminals, both initially opened at the extracted project root.
- No database or API keys are required for the default local mode.

### A. Start FastAPI backend - Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r FULL_CODE/backend/requirements.txt
$env:ALLOW_LOCAL_CATALOGUE_FALLBACK='true'
$env:ENABLE_LOCAL_MODELS='false'
$env:ENVIRONMENT='development'
cd FULL_CODE/backend
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### A. Alternative for macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r FULL_CODE/backend/requirements.txt
export ALLOW_LOCAL_CATALOGUE_FALLBACK=true
export ENABLE_LOCAL_MODELS=false
export ENVIRONMENT=development
cd FULL_CODE/backend
../../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Backend status: `http://127.0.0.1:8000/health`. API documentation: `http://127.0.0.1:8000/docs`.

### B. Start React frontend - second terminal

```bash
cd FULL_CODE/frontend
npm ci
npm run dev
```

The Vite application defaults to the local API at `http://localhost:8000`. If required, configure `VITE_API_BASE_URL=http://127.0.0.1:8000` in `frontend/.env` or the shell. Open the Vite URL (normally `http://localhost:5173`). If Vite uses another port, set the backend's `CORS_ORIGINS` accordingly.

### C. Demo the assistant

1. Open the landing page and enter the assistant workspace.
2. Ask for catalogue products within a budget, then refine the search with a follow-up.
3. Compare two products and inspect cited evidence.
4. Ask about the store's return or warranty policy and inspect the referenced clause.
5. Ask about an unavailable product category to demonstrate an honest refusal.
6. Enable voice navigation only if microphone access and the speech model are available.

Example API request in PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/chat' -ContentType 'application/json' -Body '{"message":"Show me in-stock earphones under 500 rupees"}'
```

## 8. Backend API reference

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | Runtime status and catalogue/policy diagnostics |
| GET | `/api/settings` | Non-secret configuration status |
| POST | `/api/chat` | Grounded chat turn with evidence and context |
| GET | `/api/products` | Product listing and filters |
| POST | `/api/products/search` | Structured search |
| GET | `/api/products/meta/facets` | Available filter values |
| GET | `/api/products/{product_id}` | Product details |
| POST | `/api/compare` | Product comparison |
| GET | `/api/policies` | Store policy sections |
| GET | `/api/policies/categories` | Policy topics |
| POST | `/api/policies/query` | Policy question answering |
| GET/POST | `/api/conversations` | Conversation listing and creation |
| GET | `/api/conversations/{conversation_id}` | Conversation history |
| GET | `/api/voice/status` | Voice engine status |
| POST | `/api/voice/transcribe` | Transcribe a processed audio upload |
| GET | `/api/evaluation` | Evaluation runs |
| GET | `/api/evaluation/{run_id}` | Evaluation run details |
| POST | `/api/evaluation/run` | Run development evaluation |
| POST | `/api/submission/generate` | Generate required JSONL output |

## 9. Testing, results and reproducibility

Run from the project root after installing backend dependencies and placing the official data pack:

```powershell
.\.venv\Scripts\python.exe -m pytest FULL_CODE/tests FULL_CODE/backend/tests -q
.\.venv\Scripts\python.exe FULL_CODE/scripts/generate_submission.py
```

On macOS/Linux replace the interpreter path with `.venv/bin/python`. The generator runs the official development evaluation, writes the test predictions and invokes the official format validator. The hidden test answers are not provided to participants, so the hidden test score cannot be reported.

The following checks were actually performed before submission (19 December 2026):

| Check | Observed result |
|---|---:|
| Automated backend/unit/integration tests | 60 passed |
| Frontend production build (`npm run build`) | Passed |
| Official `validate_submission` | Passed, 150 unique question IDs |
| Prediction IDs and order | All 150 match official questions |
| Invalid cited product IDs | 0 |
| Explicit structured selling prices checked | 143 |
| Incorrect structured selling prices | 0 |
| Uncited structured selling prices | 0 |
| Answer / clarify / refuse output counts | 80 / 32 / 38 |
| Mean recorded processing latency in submitted JSONL | 13.99 ms |
| Total recorded LLM input/output tokens | 0 |

The latency figure summarizes the recorded local prediction run, not browser-to-cloud round-trip latency. The price audit verifies the structured `stated_prices` values against the supplied catalogue and does not imply that every possible future response is error-free. Test scores, response relevance, policy correctness and hidden-test ranking remain subject to the official evaluation.

### Required prediction format

`submission/R3_predictions.jsonl` contains one JSON object per official test question with `question_id`, `action`, `answer_text`, `cited_product_ids`, `cited_policy_sections`, `stated_prices`, `latency_ms`, `tokens_in`, `tokens_out` and optional `stated_facts`. Do not substitute development answers or the organizer's sample output for this file.

## 10. Optional database configuration

The local demo uses the in-memory conversation repository. For persistence, configure a PostgreSQL/Supabase instance privately using the environment variables documented in `FULL_CODE/database/DATABASE_SETUP.md`, then run the provided database setup and catalogue import scripts from the project root. Environment settings include `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY` and `SUPABASE_SERVICE_ROLE_KEY` where applicable. No real credentials appear in the submitted source. PostgreSQL is optional; no Supabase account is required for local setup.

## 11. Deployment instructions

The frontend site was created on Netlify. The Render backend service was configured; successful live startup and the end-to-end integration must still be checked. These deployment details are optional for reproducing the local demo.

### Render backend (without Supabase)

Create a Python Web Service from the GitHub repository on branch `main`.

| Render setting | Value |
|---|---|
| Root directory | `FULL_CODE/backend` |
| Build command | `pip install -r requirements.txt` |
| `ENVIRONMENT` | `production` |
| `ALLOW_LOCAL_CATALOGUE_FALLBACK` | `true` |
| `ENABLE_LOCAL_MODELS` | `false` |
| `NOCAP_DATA_DIR` | `/tmp/nocap-data` |
| `FRONTEND_URL` | `https://cheery-babka-85ff0f.netlify.app` |
| `CORS_ORIGINS` | `https://cheery-babka-85ff0f.netlify.app` |

If the organizers permit private cloud hosting of the catalogue and policy, generate a Base64 ZIP containing only the two required data files from the root of the local project:

```powershell
python -c "import io,zipfile,base64,pathlib; p=pathlib.Path('R3_Grounded_Shopping_Assistant/data'); b=io.BytesIO(); z=zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED,compresslevel=9); [z.write(p/f,f) for f in ('catalogue.csv','policy.md')]; z.close(); print(base64.b64encode(b.getvalue()).decode())" | Set-Clipboard
```

In Render, add a secret file called `dataset.b64` with the clipboard contents. Do not commit the encoded dataset or expose it publicly. Use this start command:

```bash
python -c "import base64,io,zipfile; zipfile.ZipFile(io.BytesIO(base64.b64decode(open('/etc/secrets/dataset.b64').read()))).extractall('/tmp/nocap-data')" && uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

If the files are already provided in another private location, configure `NOCAP_DATA_DIR` accordingly and use the ordinary Uvicorn start command. The `render.yaml` also documents an optional database-based deployment profile; the manual settings above are the no-database profile. Verify the `/health` and `/docs` endpoints after redeploying.

### Netlify frontend

Once the backend is live, rebuild the frontend with the backend URL:

```powershell
cd FULL_CODE/frontend
npm ci
$env:VITE_API_BASE_URL='https://nocap-cart-api.onrender.com'
npm run build
```

Upload `FULL_CODE/frontend/dist/` to the existing Netlify site using its manual deployment interface. Confirm that the web app successfully calls the deployed backend. Netlify's environment setting alone does not alter an already-built static bundle. Do not include `dist/` in the source submission.

## 12. Troubleshooting and limitations

| Symptom | Resolution |
|---|---|
| Backend cannot locate `catalogue.csv` and `policy.md` | Restore the organizer's data pack or configure `NOCAP_DATA_DIR`; allow local fallback. |
| Browser reports failed fetch / CORS | Ensure the backend is running and frontend API URL and allowed origin match. |
| Render starts but reports no open port | Read startup logs; fix missing data before changing port configuration. Use `$PORT` with host `0.0.0.0`. |
| Voice transcription is unavailable | Check microphone permissions, speech model availability and runtime resources. Typed chat still works. |
| Conversation history disappears | In local mode data is stored in memory and resets with backend restarts. Configure PostgreSQL for persistence. |

Catalogue data is a static synthetic snapshot. The project does not implement real purchases, live orders, payments or continuously updated inventory. Free-tier cloud services may sleep and encounter cold starts; voice and optional model features can require extra resources. The application exposes demo APIs and is not a production retail system with complete authentication or payment security.

## 13. Security and responsible data handling

- Keep real secrets in private environment settings; `.env` files, keys, databases, models, caches and build outputs are excluded by `.gitignore`.
- Only expose verified catalogue/policy evidence; unknown values stay unknown.
- Use the authorized organizer-provided dataset only for permitted purposes; do not publicly redistribute the pack or its development/test labels.
- Model downloads are optional and are not part of the source ZIP.
- The final submission includes only project code, tests, dependency manifests, documentation and required prediction output.

---

**Submission:** `ZE26R36_RT-03.zip` — Team ZE26R36, Use Case RT-03.
