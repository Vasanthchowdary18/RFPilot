# RFPilot

RFPilot helps IT presales teams review tender PDFs. Upload a text-based PDF, search ranked passages, save a bidder profile, generate a draft and review it before approval. The report covers eligibility, technical scope, dates, required documents and risks.

**[Open RFPilot](https://rfpilot-livid.vercel.app)** ? [Sample tender PDF](frontend/public/samples/cloud.pdf) ? [Retrieval walkthrough video](docs/retrieval-demo.mp4)

## Watch RFPilot in 15 seconds

[![Play the 15-second RFPilot walkthrough](docs/rfpilot-walkthrough-preview.jpg)](docs/rfpilot-walkthrough.mp4)

[Watch the video](docs/rfpilot-walkthrough.mp4) to see a live tender upload and analysis request, followed by review and approval of a sample report.

## Review your first tender

1. Download the sample tender above and create your own account in RFPilot. The free Render backend can take about a minute to wake after inactivity.
2. Select **New tender**, upload the PDF and wait for indexing to finish.
3. Select **Generate bid analysis**. In the Harbor City sample, check the technical scope for the migration of 64 applications and compare the cited pages with the PDF.
4. Open **Chat & compliance** to inspect the evidence. Return to **Report**, select **Approve Report** and refresh to see the saved approval.

## How it works

```mermaid
flowchart LR
    UI["React on Vercel"] -->|HTTPS| API["FastAPI on Render"]
    API --> DB["MongoDB Atlas and GridFS"]
    API --> Q["Redis job queue"]
    Q --> W["ARQ worker on Render"]
    W --> DB
    W --> A["LangGraph report workflow"]
    A --> S["Atlas keyword and vector search"]
    A --> L["Gemini or Groq"]
```

## Local setup

Use Python 3.10 (tested), Node.js 22 and Docker Compose. Run these commands from the repository root in PowerShell. Keep an existing .env file intact. For a new setup copy .env.example to .env, set a private JWT_SECRET_KEY and configure your MongoDB and Redis URLs. For local development use mongodb://127.0.0.1:27017/?directConnection=true and redis://127.0.0.1:6379. The index script uses the configured database. Check its target first.

```powershell
docker compose up -d --wait
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -e "./backend[dev]"
backend/.venv/Scripts/python.exe scripts/create_indexes.py
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```

Wait until both search indexes are queryable. The API starts its own ARQ worker. The first retrieval may download CPU models. For reports, configure a working Gemini or Groq API key. Gemini takes priority when both are set. Report generation sends retrieved excerpts and saved bidder details to the configured provider. Use data authorized for this purpose.

In another terminal run the frontend and open http://localhost:5173. API documentation is at http://localhost:8000/docs.

```powershell
cd frontend
npm ci
npm run build
npm run dev
```

## Verification

From `backend` with the virtual environment activated, run the same checks as GitHub Actions against disposable local services. Set `TEST_MONGODB_URL` so the driver uses the Docker port exposed on your machine. Tests use the `rfpilot_test` database and Redis database 15.

```powershell
$env:TEST_MONGODB_URL = "mongodb://127.0.0.1:27017/?directConnection=true"
pytest
ruff check .
ruff format --check .
mypy app
```

From the repository root, run the following command for a separate synthetic benchmark. It starts a temporary API on port 18081, uses rfpilot_eval and Redis database 14, and disables hosted query rewriting. It measures retrieval against five known facts and compares with eval/baseline.json.

```powershell
backend/.venv/Scripts/python.exe eval/local.py
```

If the default local database reports SearchNotEnabled, use a fresh Atlas Local container without deleting existing volumes. Wait for startup before running the benchmark.

```powershell
docker run --rm -d --name rfpilot-eval-local -p 127.0.0.1:27019:27017 mongodb/mongodb-atlas-local:latest
$env:EVAL_MONGO_PORT = "27019"
backend/.venv/Scripts/python.exe eval/local.py
```

To use this alternate container for the app, set MONGODB_URL to mongodb://127.0.0.1:27019/?directConnection=true in the API terminal before creating the app indexes and launching Uvicorn. This container is disposable and loses its contents when stopped.

## Deployment

Vercel builds the frontend using the root `vercel.json`. Render runs FastAPI and its embedded worker. Both use the `main` branch. Set `WEB_ORIGIN` on Render to the production frontend origin and `VITE_API_URL` in the frontend build to the HTTPS API origin. Configure database and model credentials in Render's private environment settings. [Backend health](https://rfpilot-api-vasanth-1826.onrender.com/api/v1/health)

Production verification covered account isolation, PDF indexing, cited retrieval, AI report generation and approval that persisted after refreshing the browser.

## Stack

Python, FastAPI, Pydantic, Motor, MongoDB GridFS, Atlas Search, Redis, ARQ, PyMuPDF, pdfplumber, FastEmbed, LangGraph, LangChain, Gemini or Groq, React 18, TypeScript, Vite and GitHub Actions.

## Local bid workspace

If you already have a separate Atlas Local container on port 27019, start that container first and run `./scripts/start-local.ps1 -MongoPort 27019` instead of the default command. This selects the database for the current API process only. The default and alternate databases have separate accounts and documents.

On this Windows setup, run `./scripts/start-local.ps1` from PowerShell after installing dependencies and starting Docker Desktop. The script starts Compose and the API, using IPv6 loopback for Docker Atlas because a separate Windows MongoDB listens on IPv4. Run `npm run dev` in frontend in a second terminal. The script leaves .env unchanged.

Open /dashboard for the latest 100 reports. Compare two completed analyses, or open a report and expand Retrieved passages. Use the suggestions to add candidate requirements, then verify the exact page and wording against the PDF. Suggestions cover retrieved excerpts only. Page ranges come from document sections. Save before approving. Approval locks the matrix. A mandatory gap triggers a no-bid recommendation. Unknowns and missing notes require review. The recommendation is advisory and report approval does not submit a bid.

Download the CSV and Markdown files locally. Proposal drafts are editable in the tab only. Download before navigating away.

### Optional settings

- GEMINI_MODEL and GEMINI_BACKUP_MODEL select the primary and fallback models. Use an empty backup value to disable the backup. ALLOW_GROQ_FALLBACK defaults to false. Turning it on with both keys configured can send prompts and document excerpts to Groq when Gemini fails.
- EMBEDDED_WORKER defaults to true. For a separate worker set it to false and start `arq app.workers.settings.WorkerSettings` from backend in the virtual environment. Both processes need identical database and model settings.
- For English OCR on sparse pages, install Tesseract language data and export TESSDATA_PREFIX in the API or worker process environment pointing to the directory containing eng.traineddata. Check extracted text before relying on it.

## Bid intelligence

The dashboard includes pipeline counts, a private PDF text library and recent AI calls. Library search matches literal text. Only extracted pages are retained, with a 10 MB upload limit. The report chat sends the question, previous turn and up to five retrieved excerpts to the configured provider. Citations link to section page ranges. Verify the answer against the source. Chat and assessment results stay in the open tab.

Save the compliance matrix first. Readiness sends the report, up to 30 saved checks and up to two relevant page excerpts per selected company file to the model. The assessment weights eligibility 35, technical 30, schedule 20 and risk 15. A matching quote is necessary for positive points but does not prove compliance. Review the underlying credentials, especially expiry dates. A mandatory gap overrides a positive recommendation.

### Monitoring

The latest 100 model events appear under AI activity. Specialist, critic, writer, chat and assessment calls are recorded as logical calls including retries. Query rewriting and embeddings are excluded. Records contain account ID, agent, model, time, tokens, outcome and estimated cost. No prompts or answers are exported.

Optional .env settings for an existing Langfuse project:

```dotenv
LANGFUSE_BASE_URL=http://localhost:3000
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
MODEL_RATES={}
```

Restart the API and any standalone worker after configuring. Use the server origin without a path. Export uses OTLP/HTTP JSON with Basic authentication. Each logical call sends a generation span. Use HTTPS for remote servers. MODEL_RATES maps the exact model name shown in AI activity to a pair of USD prices per million input and output tokens. Leave it empty if rates are unknown. Estimates exclude cached-token discounts, quota adjustments and provider-specific charges. No Langfuse server or paid account is provisioned.

## Free hosting configuration

The hosted backend uses `ENABLE_RERANKER=false` to reduce memory use. It orders passages by combining vector and keyword rankings with reciprocal rank fusion. Local runs enable cross-encoder reranking by default. `AI_CALLS_PER_DAY` limits logical model calls and excludes provider retries.
