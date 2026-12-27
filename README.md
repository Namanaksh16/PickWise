# PickWise — Find the Best. Buy Smarter.

PickWise is a full-stack, AI-powered shopping research platform. It turns plain-language shopping requests into an evidence-backed shortlist: it parses the request, gathers listings from permitted sources, merges duplicates, compares prices including shipping, analyses indexed review text, and ranks products with a transparent, versioned PickWise Score.

- **Frontend:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4, shadcn-style components, Framer Motion, Lucide, TanStack Query, Zustand, React Hook Form + Zod, Recharts.
- **Backend:** FastAPI, SQLAlchemy 2, Pydantic v2, Alembic, PostgreSQL (pgvector-ready image), Redis cache (memory fallback), Celery worker + beat, Argon2id passwords, HttpOnly cookie sessions, CSRF double-submit, RBAC.

---

## Quick start

### Option A — Docker Compose (preferred)

Requires Docker Desktop / Docker Engine with Compose v2.

```bash
cp .env.example .env          # optional: change SESSION_SECRET before non-local use
docker compose up --build
```

- App: http://localhost:3000
- API: http://localhost:8000/api/v1/health
- Swagger UI: http://localhost:8000/api/docs

Services: `db` (pgvector/pgvector:pg16), `redis`, `backend` (runs `alembic upgrade head` then uvicorn), `worker` (Celery), `beat` (Celery beat), `frontend` (Next.js production build).

### Option B — Local development without Docker

Tested on Windows with Python 3.14 and Node 24. Python 3.12+ and Node 20.9+ should work.

**Backend** (terminal 1):

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
# Default DATABASE_URL is SQLite (./pickwise_dev.db). Demo data seeds automatically in demo mode.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Frontend** (terminal 2):

```bash
cd frontend
npm ci --legacy-peer-deps
npm run dev
```

Open http://localhost:3000. The Next.js dev server proxies `/api/*` to `BACKEND_URL` (default `http://localhost:8000`), so the browser only talks to one origin and cookies stay first-party.

### Demo accounts (seeded in demo / hybrid mode)

| Role | Email | Password |
| --- | --- | --- |
| Shopper | `demo@pickwise.local` | `Demo@12345` |
| Admin | `admin@pickwise.local` | `Admin@12345` |

The login page has one-click buttons for both accounts in demo mode. Change or remove these accounts before any public deployment.

---

## Data modes

Set `DATA_MODE` in `.env`:

| Mode | What is shown | Seeding |
| --- | --- | --- |
| `demo` | 75 synthetic products across 11 categories, labelled "Demo". | Synthetic demo catalogue is seeded on start. |
| `live` | Only live products from configured, permitted providers. Synthetic data is never seeded or displayed. | No synthetic seeding. |
| `hybrid` | Live products and the demo catalogue; every product, offer and review keeps its synthetic/live label. | Synthetic seeding on start. |

Synthetic data is never mixed silently into live results. Every product card, product page, chat answer and comparison states its source type.

---

## Commands

| Task | Command |
| --- | --- |
| Backend dev server | `cd backend && ../.venv-backend/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` (or activate your own venv) |
| Frontend dev server | `cd frontend && npm run dev` |
| Backend tests | `cd backend && python -m pytest -q -W ignore` |
| Frontend unit/component tests | `cd frontend && npm test` |
| Frontend lint / typecheck / build | `npm run lint`, `npm run typecheck`, `npm run build` |
| Playwright e2e (manual) | start both servers, then `cd frontend && npx playwright install chromium && npm run test:e2e` |
| Apply migrations | `cd backend && alembic upgrade head` |
| Seed demo data manually | `cd backend && python -c "from app.database.session import SessionLocal; from app.database.seed import run_seed; db=SessionLocal(); print(run_seed(db)); db.close()"` |
| Celery worker (Redis required) | `cd backend && celery -A app.workers.celery_app.celery_app worker --loglevel=info` |
| Celery beat (Redis required) | `cd backend && celery -A app.workers.celery_app.celery_app beat --loglevel=info` |
| Build production images | `docker compose build` |

On this machine the backend virtual environment is `.venv-backend`, so tests run with `cd backend && ../.venv-backend/Scripts/python -m pytest -q -W ignore`.

---

## Feature overview

- **Natural language search** (English, Hindi, Hinglish): budget, category, features, colours, sizes, brands, use case, device brand ("for Samsung"). Strict budget filtering, typo correction, suggestions, voice input where the browser supports it.
- **Progressive search**: `POST /api/v1/search/natural` creates a background job; the UI polls `/search/status/{id}` and shows the real pipeline stages, and `/search/stream/{id}` provides Server-Sent Events.
- **Providers** with failure isolation, timeouts and concurrency: demo catalogue, generic JSON feed, and honest "not configured" stubs for Amazon PA-API, Flipkart Affiliate and web search.
- **Product matching & normalisation**: GTIN/model/brand/title similarity, variant-aware matching, duplicate offers merged, ambiguous pairs sent to an admin review queue.
- **Review analysis**: aspect sentiment, pros/cons/complaints, durability feedback, who should buy/avoid, and review-trust checks (duplicate text, burst timing, rating skew) that lower confidence.
- **PickWise Score**: versioned weighted ranking with Bayesian-adjusted ratings, neutral handling of missing evidence, separate evidence-confidence value, and per-component reasons.
- **WiseBot assistant**: grounded answers, follow-up questions for vague requests, product Q&A that refuses to invent specifications, optional LLM phrasing layer with number grounding.
- **Compare** up to 5 products: differences-only view, best value per row, AI summary, optional save/share link.
- **Price tracking**: price history chart (7/30/90/180/365 days), deal labels from observed history, price alerts, in-app notifications, checkable by the in-process scheduler or Celery.
- **Accounts**: profile, preferences, wishlist, recently viewed, recent searches, saved comparisons, personalised recommendations, notifications, data export, account deletion. Guests can search, compare and chat.
- **Admin dashboard**: metrics, provider health and errors, jobs, cache stats, data freshness, products, categories, review queue, ranking configuration with version history and audit logs, users, logs.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — components, request flow, ranking, data model (Mermaid ERD).
- [API](docs/API.md) — endpoint overview and conventions (full OpenAPI at `/api/docs`).
- [Deployment](docs/DEPLOYMENT.md) — Docker Compose, VPS, container hosting, Vercel, managed PostgreSQL/Redis, migrations, backups, monitoring, HTTPS.
- [Integrations](docs/INTEGRATIONS.md) — credentials, what is implemented vs. stub, approval-gated providers.
- [Known limitations](docs/KNOWN_LIMITATIONS.md) — honest scope and gaps.
- [Costs](docs/COSTS.md) — estimated operating cost breakdown.
- [Feature checklist](docs/FEATURE_CHECKLIST.md) — spec requirement status.
- [PROGRESS.md](PROGRESS.md) — completed, pending, tests executed, known issues, next steps.

## Project structure

```
pickwise/
├── frontend/            Next.js app (app/, components/, hooks/, lib/, store/, public/, tests/, Dockerfile)
├── backend/             FastAPI app (app/, migrations/, tests/, alembic.ini, Dockerfile, docker-entrypoint.sh)
├── docs/                ARCHITECTURE, API, DEPLOYMENT, INTEGRATIONS, KNOWN_LIMITATIONS, COSTS, FEATURE_CHECKLIST
├── .github/workflows/   CI (backend tests, frontend lint/typecheck/tests/build)
├── docker-compose.yml   PostgreSQL (pgvector), Redis, backend, Celery worker, Celery beat, frontend
├── .env.example         documented configuration template
├── PROGRESS.md          living status file
└── README.md
```

## Honest notes

- No live retailer API is enabled in this repository. Without `PRODUCT_FEED_URL`, only demo data exists (demo/hybrid mode) or no products exist (live mode).
- PickWise does not scrape retailer websites. Amazon and Flipkart integrations require programme approval and are stubs until then.
- Demo prices, reviews and ratings are synthetic and clearly labelled. They are not real products.
- Google OAuth, SMTP email and the LLM layer are implemented but disabled until you provide credentials.
- Docker Compose, Celery, and Playwright browser runs were **not executed** on the build machine (no Docker/Redis/browsers available); see `PROGRESS.md` for exactly what was verified.

## License / use

This project is provided as a working reference implementation. Before publishing it, review retailer terms of service, add your own privacy policy and terms, replace the demo accounts, set a strong `SESSION_SECRET`, and enable HTTPS with `COOKIE_SECURE=true`.
#   P i c k W i s e  
 