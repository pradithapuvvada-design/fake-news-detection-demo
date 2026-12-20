# Fake News Detection Platform

Checks news text, headlines and links and returns a credibility score, a verdict (REAL / UNCERTAIN / FAKE),
writing-style indicators, a website reputation check and word-level explanations. Requirements: the SRS
(`SRS-FND-2026-001`), kept in `docs/`.

**Status:** all must-have and should-have requirements are implemented and tested (see `docs/requirements-coverage.md`).
Out of the box the app runs with a **tiny demo model** so it works on a fresh clone; train the real models (`ml/README.md`)
before judging accuracy.

## Quick start (Docker)

```bash
cp .env.example .env          # then set JWT_SECRET and ADMIN_PASSWORD
docker compose up --build
```

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| API + interactive docs | http://localhost:8000/docs |
| Health check (shows the active model) | http://localhost:8000/health |

The API applies database migrations on start and creates the admin account from `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
Log in as that admin, open **People**, and give teammates the *fact-checker* role.

RoBERTa + SHAP need heavy packages: `docker compose build --build-arg INSTALL_ML=true api worker`.

## Run without Docker (simplest)

Docker is optional. It only starts PostgreSQL, Redis, the API, a Celery worker and the frontend together.
Without it the app still works: it uses a local SQLite file and runs analysis inside the API process.

```bash
# Terminal 1: backend (Python 3.11+). No environment variables needed.
cd backend
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000

# Terminal 2: frontend (Node 20+)
cd frontend
npm install
npm run dev                                              # open http://localhost:5173
```

What happens automatically: `backend/fnd.db` is created, the migrations are applied, and if Redis is not running the API
runs each analysis itself (you will see one warning about Redis in the log). Tables, the model and the admin account
need no manual steps. To get an admin login, set `ADMIN_EMAIL` and `ADMIN_PASSWORD` before starting the backend.

Do **not** copy the root `.env.example` into `backend/` for this mode: its `db` and `redis` host names only exist inside Docker.

Tests and lint: `cd backend && pip install -r requirements-dev.txt && pytest -q && ruff check .`

### Hosting it somewhere (no Docker)

- Backend: `uvicorn app.main:app --host 0.0.0.0 --port 8000` (no `--reload`). Set `JWT_SECRET` to a long random value,
  and `CORS_ORIGINS` to the address of your frontend. Use PostgreSQL (`DATABASE_URL=postgresql+psycopg2://...`) if more than
  one process or a restart-prone host is involved; SQLite is fine for a demo on one machine with a persistent disk.
- Frontend: `VITE_API_BASE=https://your-backend.example.com npm run build`, then serve `frontend/dist` as static files.
- Free hosts that wipe the disk on restart will lose the SQLite file (accounts and history). Use PostgreSQL there.

### Troubleshooting

- **A red error in the UI**: it now says what failed. For "HTTP 500" open the terminal running the backend and read the last
  error. For "Could not reach the server" the backend is not running, or `VITE_API_BASE` / the Vite proxy points to the wrong place.
- **Slow first check**: the model loads on the first request.

## How it works

```
React (Vite) --REST/WebSocket--> FastAPI --enqueue--> Celery worker (Redis broker)
                                   |                    scrape -> language/style/domain checks
                                   |                    -> classifier + stylometric -> ensemble -> SHAP
                                   +------ PostgreSQL <-----------------------------------------+
```

Score = weighted mix of the text classifier, the stylometric model and the website trust score
(`WEIGHT_*` settings; missing parts are left out and the weights renormalised). Scores between `UNCERTAIN_LOW` and
`UNCERTAIN_HIGH` (40 to 60) are labelled UNCERTAIN. The verdict is published before the slower word-level
explanation finishes.

## Repository layout

```
backend/app/
  main.py           FastAPI app (wiring + admin seed)
  core/             config, security (bcrypt, JWT), deps (auth, roles), rate_limit
  api/              auth, analyze (+WebSocket), history (+PDF), feedback, moderation, domains, admin
  schemas/          analysis.py = the shared contract, api.py = everything else
  models/           SQLAlchemy models (SRS 3.5)
  db/               engine and session
  services/         scraper (+SSRF guard), linguistic, domain_reputation, report_pdf, jobs, language
  ml/               pipeline, ensemble, classifier (baseline / RoBERTa), stylometric, explain, demo_data
  workers/          Celery app and tasks
backend/migrations/ Alembic (source of truth for the schema)
backend/tests/      pytest suite
database/           schema.sql (generated reference)
ml/                 offline training and evaluation (datasets and weights are git-ignored)
frontend/           React 18 + Vite
docs/               SRS, model card, requirements coverage
```

## Who owns what

| Area | Owner | SRS requirements |
|---|---|---|
| API, auth/RBAC, rate limiting, database and migrations, Celery wiring, history, feedback, moderation, PDF, Docker and CI | Backend A | FR-001, 006-008, 015-024; NFR-S, NFR-PT |
| Scraper and SSRF protection, linguistic features, WHOIS, RoBERTa and stylometric models, SHAP | Backend B | FR-003-005, 009-014; NFR-P, NFR-ML |
| Frontend | Frontend devs | UI parts of all FRs; NFR-U |

Fill in names in this table.

## The contract

`backend/app/schemas/analysis.py` defines the request and result shapes. `ml/pipeline.py:analyze` must keep returning
`AnalysisResult`; the API and frontend depend on it. Changes to this file need approval from both backend devs and
the frontend. (Compared with the skeleton, two optional fields were added: `verified_by_fact_checker`, `original_verdict`.)

Score conventions: `score` is 0-100 (higher = more credible); component scores are 0-1 probability of REAL;
SHAP weight > 0 pushes toward REAL, < 0 toward FAKE.

## Team workflow

- `main` is protected: work on branches (`feat/auth-jwt`, `feat/scraper-ssrf`), open a PR, one review, CI green.
- Issue titles start with the requirement ID, e.g. `FR-010 SSRF protection`.
- Changed a model? Run `alembic revision --autogenerate -m "..."`. CI fails if a migration is missing.
- Never commit `.env`, datasets or model weights.

## Known limits (be upfront about these in the presentation)

- The demo model is not accurate; the numbers in NFR-ML-01 are only met after you train on WELFake.
- RoBERTa fine-tuning and SHAP code is written but **was not run** in development (it needs a GPU and large downloads). Benchmark it first (TBD-02, risk I-03).
- The scraper checks that a host is public before fetching, but cannot fully stop DNS rebinding (risk I-06).
- Google ClaimReview integration (FR-025, optional) is not built (TBD-01).
- Guest rate limiting uses the client IP. Behind a proxy set `TRUST_PROXY_HEADERS=true`.
