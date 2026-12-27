# Deployment guide

> **Verification note:** The Docker Compose stack, Dockerfiles, Celery services and provider-hosted steps below were written for current platform conventions but were **not executed** on the build machine (Docker, Redis and cloud accounts were unavailable there). The local non-Docker path (SQLite + uvicorn + Next.js) **was executed and verified**. Always try `docker compose up --build` in your own environment before relying on this guide for production.

## 1. Build and run locally with Docker Compose

Requirements: Docker Engine / Docker Desktop with Compose v2, ~4 GB free RAM, ports 3000 and 8000 free.

```bash
cp .env.example .env
# Edit .env: set a strong SESSION_SECRET (e.g. `openssl rand -hex 32`).
docker compose up --build
```

What happens:

1. `db` starts PostgreSQL 16 from the `pgvector/pgvector:pg16` image (pgvector is available for future embedding features; this version does not create vector columns).
2. `redis` starts with append-only persistence.
3. `backend` builds `backend/Dockerfile`; its entrypoint runs `alembic upgrade head`, then `uvicorn app.main:app` on port 8000. In demo/hybrid mode the synthetic demo catalogue and demo users are seeded on first start.
4. `worker` and `beat` run Celery using Redis as broker and schedule price-alert checks, catalogue refresh and session cleanup.
5. `frontend` builds `frontend/Dockerfile` with `BACKEND_URL=http://backend:8000`, so `/api/*` is proxied over the internal network.

Useful commands:

```bash
docker compose ps
docker compose logs -f backend
docker compose exec backend alembic current
docker compose exec backend alembic upgrade head
docker compose build            # rebuild images
docker compose down             # stop (keeps volumes)
docker compose down -v          # stop and delete database/redis volumes
```

> Port conflicts: compose publishes only `3000` and `8000`. PostgreSQL and Redis are internal to the compose network. If you already run PostgreSQL on 5432 locally, nothing conflicts.

### Demo accounts in a container

`admin@pickwise.local / Admin@12345` and `demo@pickwise.local / Demo@12345` are seeded in demo/hybrid mode when `DEMO_SEED_ON_START=true`. **Disable seeding and remove or change these accounts for any public deployment.**

## 2. Local development without Docker (verified)

```bash
# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate          # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements-dev.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend (second terminal)
cd frontend
npm ci --legacy-peer-deps
npm run dev
```

Default backend database is SQLite `backend/pickwise_dev.db`; delete the file to reset local data. `alembic upgrade head` also works with SQLite (`DATABASE_URL=sqlite:///./pickwise_dev.db`) and is used to create a fresh schema; the app also calls `init_db()` at startup for convenience in development.

## 3. Environment configuration for production

Set at minimum:

| Variable | Production value |
| --- | --- |
| `APP_ENV` | `production` |
| `DATA_MODE` | `demo`, `live` or `hybrid` |
| `DATABASE_URL` | `postgresql+psycopg://USER:PASSWORD@HOST:5432/DB?sslmode=require` |
| `REDIS_URL` | `redis://:PASSWORD@HOST:6379/0` (TLS URLs supported by redis-py) |
| `SESSION_SECRET` | 32+ random bytes, stored in a secret manager |
| `COOKIE_SECURE` | `true` |
| `FRONTEND_URL` | `https://app.yourdomain.com` |
| `ALLOWED_ORIGINS` | `https://app.yourdomain.com` (add `https://www.…` if used) |
| `DEMO_SEED_ON_START` | `false` in live mode; `true` only if you intentionally seed demo data |
| `NEXT_PUBLIC_API_URL` | Leave unset when the frontend proxies `/api/*`; set only for split-domain setups |

Optional credentials are documented in `.env.example` and `docs/INTEGRATIONS.md`.

### Database migrations

- Run `alembic upgrade head` before starting new backend versions (the container entrypoint does this automatically).
- Initial migration: `backend/migrations/versions/0001_initial_initial_schema.py`.
- Create a new migration after model changes: `cd backend && alembic revision --autogenerate -m "describe change"` then review the file and run `alembic upgrade head`.
- For zero-downtime releases, use expand/contract migrations (add nullable columns, backfill, then switch code, then drop).

### Seeding

- Automatic in-container seeding happens on startup for demo/hybrid mode.
- Manual: `python -c "from app.database.session import SessionLocal; from app.database.seed import run_seed; db=SessionLocal(); print(run_seed(db)); db.close()"`.
- For live mode, ingest your own catalogue with a permitted feed (`PRODUCT_FEED_URL`) or add listings through the ingestion service. Live mode never seeds synthetic products.

## 4. Single VPS with Docker Compose (recommended small deployment)

1. Provision Ubuntu 22.04/24.04 with 2 vCPU / 4 GB RAM, open ports 80 and 443 (keep 3000/8000 closed publicly).
2. Install Docker Engine and the Compose plugin.
3. Clone the repository to `/opt/pickwise`, create `.env` with production values.
4. In `docker-compose.yml` remove the published ports for `backend` (keep `frontend:3000`) or bind both to `127.0.0.1`.
5. Put a TLS reverse proxy in front of the frontend. Example Caddy (`/etc/caddy/Caddyfile`):
   ```
   app.yourdomain.com {
       encode zstd gzip
       reverse_proxy 127.0.0.1:3000
   }
   ```
   Caddy obtains and renews Let's Encrypt certificates automatically. With nginx, use `certbot --nginx` and proxy `/` to `127.0.0.1:3000`.
6. `docker compose up -d --build`.
7. Set `FRONTEND_URL=https://app.yourdomain.com`, `ALLOWED_ORIGINS=https://app.yourdomain.com`, `COOKIE_SECURE=true` in `.env`, then `docker compose up -d`.
8. Optional: run a second compose override that runs only `worker`/`beat` on another host if CPU contention appears.

## 5. Container-based backend hosting (Render, Railway, Fly.io, AWS ECS, Azure Container Apps, Google Cloud Run)

General steps (verify current limits and pricing on each provider before choosing):

1. Build `backend/Dockerfile` and push to your registry.
2. Set the environment variables from section 3. Use a managed PostgreSQL and managed Redis (below).
3. Start command: the image entrypoint already runs `alembic upgrade head` and starts uvicorn on port 8000. If the platform overrides the command, run the same two steps.
4. Health check path: `/api/v1/health` (readiness: `/api/v1/ready`).
5. **Scheduler choice:** by default one process runs an in-process alert scheduler. On platforms that scale to multiple instances, either (a) run exactly one backend instance, (b) move alert checks to the Celery worker + beat services (set `REDIS_URL`), or (c) use the platform's cron to call an internal job endpoint. Running multiple in-process schedulers is safe for correctness (alerts trigger once) but wastes work.
6. Serverless platforms (e.g. Cloud Run) that throttle CPU between requests are a poor fit for the in-process scheduler; use Celery worker/beat or external cron there.
7. Long-running SSE streams (`/search/stream/{id}`) need streaming support from the platform/proxy; the frontend uses polling by default, so SSE is optional.

Deploy `worker` and `beat` as separate services from the same image with commands:
- worker: `celery -A app.workers.celery_app.celery_app worker --loglevel=info`
- beat: `celery -A app.workers.celery_app.celery_app beat --loglevel=info`
(Override the entrypoint, as compose does.)

## 6. Vercel frontend

1. Import the repository in Vercel, set **Root Directory** to `frontend`.
2. Framework preset: Next.js. Build command `npm run build`; install command `npm ci --legacy-peer-deps` (or add `.npmrc` with `legacy-peer-deps=true`).
3. Environment variables: `BACKEND_URL=https://api.yourdomain.com` (used by Next.js rewrites to proxy `/api/*`). Because rewrites are compiled at build time, set `BACKEND_URL` before building and redeploy if the API URL changes.
4. On the backend, add the Vercel domain(s) to `ALLOWED_ORIGINS` and set `FRONTEND_URL=https://your-app.vercel.app`.
5. Cookies remain first-party on the Vercel domain because the browser only calls `/api/*` on that domain and Vercel proxies to the backend. Confirm the proxy forwards `Set-Cookie` headers for your plan/tier; if you use a direct API URL instead (`NEXT_PUBLIC_API_URL`), configure CORS with credentials and use `COOKIE_SECURE=true`.
6. Vercel serverless functions do not run long-lived workers; keep the backend + Celery/beat on a container host.

## 7. Managed PostgreSQL

- Supported: any PostgreSQL 14+ (tested dialect: PostgreSQL via SQLAlchemy 2 / psycopg 3; local tests ran on SQLite).
- Create a database and user, require TLS, restrict network access to the backend hosts.
- `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DB?sslmode=require`.
- Run `alembic upgrade head` during release (backend entrypoint does it).
- Backups: enable automated daily snapshots with point-in-time recovery if available; keep 7–30 days depending on your recovery needs.
- The initial migration creates standard relational tables only; pgvector is optional and unused in this version.

## 8. Managed Redis

- Any Redis 6+ compatible service (Redis Cloud, Upstash, ElastiCache, Azure Cache for Redis).
- `REDIS_URL=redis://:PASSWORD@HOST:PORT/0` (use `rediss://` when TLS is required).
- Used for the response cache and as Celery broker/result backend. If Redis is unavailable, the cache falls back to memory at process start; Celery tasks will fail until Redis returns. The API still works without Redis (in-process scheduler).
- No Redis persistence is required for correctness; cache entries are TTL-bound.

## 9. Backups

- **Database**: provider snapshots or `pg_dump`:
  ```bash
  docker compose exec -T db pg_dump -U pickwise -F c pickwise > backup-$(date +%F).dump
  # restore into a fresh database:
  docker compose exec -T db pg_restore -U pickwise -d pickwise --clean --if-exists < backup-YYYY-MM-DD.dump
  ```
  Schedule daily dumps to off-host storage and test restores quarterly.
- **Redis**: optional (cache only). The compose volume keeps AOF data, but losing it does not lose user data.
- **Secrets / `.env`**: store in a secret manager, not in git. `.gitignore` excludes `.env`.
- **Uploaded files**: none — PickWise stores no user uploads. Avatar URLs are external links.

## 10. Monitoring

- **Health**: `GET /api/v1/health` (liveness) and `GET /api/v1/ready` (DB + cache + providers). Compose defines container health checks for `db`, `redis` and `backend`.
- **Logs**: the backend writes structured JSON logs to stdout (`request_id`, method, path, status, duration_ms). Ship stdout to your log platform (Docker logs, CloudWatch, Loki, etc.).
- **Admin dashboard**: `/admin` shows provider health and failures, job status, cache stats, data freshness, search analytics and audit logs.
- **Suggested alerts**: `/api/v1/health` non-200 for 2 minutes; `/api/v1/ready` `status != ready`; increased provider error rate in `provider_requests`; failed Celery tasks; disk usage of PostgreSQL volume.
- **Sentry/APM**: not integrated; add an APM agent or OpenTelemetry exporter to uvicorn if needed.

## 11. HTTPS checklist

- Terminate TLS at the reverse proxy or platform load balancer; never expose uvicorn directly to the internet without TLS.
- Set `COOKIE_SECURE=true` so session/CSRF cookies are `Secure`.
- Set `FRONTEND_URL` and `ALLOWED_ORIGINS` to the exact HTTPS origins.
- Keep `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` and `Referrer-Policy` headers (set by the backend; mirror on the proxy for static assets if desired).
- For Google OAuth, register `https://api.yourdomain.com/api/v1/auth/google/callback` as an authorised redirect URI.
- Use HSTS at the proxy once HTTPS is confirmed stable.

## 12. Production hardening checklist

- [ ] Change `SESSION_SECRET` and remove demo accounts (`DEMO_SEED_ON_START=false`, live data or your own seed).
- [ ] `COOKIE_SECURE=true`, HTTPS only, correct `ALLOWED_ORIGINS`.
- [ ] Rotate database/Redis/SMTP/LLM credentials; store in a secret manager.
- [ ] Restrict PostgreSQL and Redis to private networks.
- [ ] Configure backups and test a restore.
- [ ] Configure SMTP so verification/reset links are emailed (the `dev_*_url` fields disappear once SMTP is configured or `APP_ENV=production`).
- [ ] Review provider terms of service and add your own privacy policy/terms.
- [ ] Document who is allowed to use the admin role; admins cannot demote themselves.
- [ ] Set up log retention and uptime monitoring.
