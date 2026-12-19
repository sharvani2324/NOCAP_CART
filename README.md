# NOCAP CART — No Cap. Just Verified Shopping

Team ID: ZE26R36 | Use Case ID: RT-03 (R3)

NOCAP CART is a grounded shopping assistant for the synthetic Saffron Retail Group catalogue. It retrieves product and policy evidence, answers supported questions, clarifies ambiguous requests, and refuses unsupported claims. It supports product search, comparison, multi-turn conversation, and English/Hinglish input. The frontend uses React, TypeScript, Vite and Tailwind; the backend uses FastAPI, Python, scikit-learn and RapidFuzz. PostgreSQL persistence and local models are optional.

## Run locally (no database required)

Prerequisites: Python 3.12+, Node.js 20+, and the official organizer-provided R3 data pack. Place that pack at `R3_Grounded_Shopping_Assistant/` beside `FULL_CODE/`, or set `NOCAP_DATA_DIR` to its `data/` directory. The application requires `catalogue.csv` and `policy.md`. The official pack is not redistributed in this source-code ZIP.

From the extracted project root, in PowerShell:

```powershell
cd FULL_CODE/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:ALLOW_LOCAL_CATALOGUE_FALLBACK='true'
$env:ENABLE_LOCAL_MODELS='false'
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal (from project root):

```powershell
cd FULL_CODE/frontend
npm ci
$env:VITE_API_BASE_URL='http://127.0.0.1:8000'
npm run dev
```

Open the URL printed by Vite (normally http://localhost:5173). API documentation: http://127.0.0.1:8000/docs. Local mode stores conversation state in memory and does not persist it after restart.

## Tests and outputs

From the project root, with backend dependencies installed and the official pack available:

```powershell
python -m pytest FULL_CODE/tests FULL_CODE/backend/tests -v
python FULL_CODE/scripts/generate_submission.py
```

The required prediction file is `submission/R3_predictions.jsonl`. The included file has one prediction per official test question. Official evaluation tools and data are supplied by the organizers. Optional PostgreSQL setup instructions are in `FULL_CODE/database/DATABASE_SETUP.md`.

## Deployment

Frontend: [Netlify](https://cheery-babka-85ff0f.netlify.app). Backend service: [Render](https://nocap-cart-api.onrender.com). These are the configured deployment URLs; their live integration must be confirmed after deployment.

### Render backend (without Supabase)

Create a Python web service from the GitHub repository on branch `main`.

| Setting | Value |
|---|---|
| Root directory | `FULL_CODE/backend` |
| Build command | `pip install -r requirements.txt` |
| Environment | `production` |
| `ALLOW_LOCAL_CATALOGUE_FALLBACK` | `true` |
| `ENABLE_LOCAL_MODELS` | `false` |
| `NOCAP_DATA_DIR` | `/tmp/nocap-data` |
| `FRONTEND_URL` | `https://cheery-babka-85ff0f.netlify.app` |
| `CORS_ORIGINS` | `https://cheery-babka-85ff0f.netlify.app` |

If organizer rules permit private cloud hosting, package only `catalogue.csv` and `policy.md` in a ZIP, encode it as Base64 and add it as the Render secret file `dataset.b64`. Do not commit or publicly post the encoded dataset.

Start command:

```bash
python -c "import base64,io,zipfile; zipfile.ZipFile(io.BytesIO(base64.b64decode(open('/etc/secrets/dataset.b64').read()))).extractall('/tmp/nocap-data')" && uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Verify `/health` and `/docs` once the service is live. Free-tier services may cold start and in-memory conversations are lost on restart. If deploying with a different private data location, set `NOCAP_DATA_DIR` accordingly and use the normal Uvicorn start command.

### Netlify frontend

Set the backend URL when building the frontend; since the site uses manual Netlify Drop, rebuild and upload the resulting `dist/` folder to the existing site.

```powershell
cd FULL_CODE/frontend
npm ci
$env:VITE_API_BASE_URL='https://nocap-cart-api.onrender.com'
npm run build
```

No API keys or database credentials are needed for the local demo. Optional credentials must be configured privately, never committed.

## Structure

- `README.md`: project description and run instructions
- `.gitignore`: exclusions
- `FULL_CODE/`: source, dependency manifests, tests, and optional database/deployment configuration
- `submission/R3_predictions.jsonl`: required output
