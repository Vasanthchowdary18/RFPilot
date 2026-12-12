# RFPilot

Agentic RFP intelligence for IT services presales teams.  
Upload a 50-200 page RFP PDF; get a cited bid analysis with eligibility, technical requirements, key dates, risk flags, and a draft proposal outline.

---

## Local development setup

### Prerequisites
- Python 3.11+
- Docker + Docker Compose

### 1. Clone and configure
```bash
git clone <repo-url>
cd rfpilot
cp .env.example .env          # fill in real values if needed; defaults work locally
```

### 2. Start services (MongoDB + Redis)
```bash
docker compose up -d
```

### 3. Install backend dependencies
```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

### 4. Run the API
```bash
uvicorn app.main:app --reload
# → http://localhost:8000
# → http://localhost:8000/docs  (Swagger UI)
```

### 5. Run tests
```bash
pytest
```

### 6. Lint, format, type-check
```bash
ruff check .
ruff format --check .
mypy app
```

---

## Key endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/health` | Liveness + Mongo/Redis readiness |
| POST | `/api/v1/auth/signup` | Register a new user |
| POST | `/api/v1/auth/login` | Get access + refresh tokens |
| POST | `/api/v1/auth/refresh` | Rotate refresh token |
| PUT | `/api/v1/me/company-profile` | Upsert company profile |

---

## Tech stack

Python 3.11 · FastAPI · Motor · Redis · JWT · bcrypt · structlog · ruff · mypy · pytest

See [CLAUDE.md](CLAUDE.md) for the full architecture and build plan.
