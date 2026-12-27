# PROGRESS

Last updated: 2026-12-27

PickWise is implemented end to end: FastAPI backend, Next.js frontend, database models and initial Alembic migration, demo catalogue, ranking and review analysis, WiseBot, compare, alerts, dashboards, tests, Docker/Compose/CI, and documentation.

## Verified in this environment

Executed on the build machine (Windows, Python 3.14 virtualenv `.venv-backend`, Node 24, SQLite, no Docker/Redis/browser binaries):

| Check | Command | Result |
| --- | --- | --- |
| Backend test suite | `cd backend && ../.venv-backend/Scripts/python -m pytest -q -W ignore` | **75 passed** in ~6.9s |
| Frontend lint | `cd frontend && npm run lint` | exit 0 (0 errors, 0 warnings) |
| Frontend typecheck | `cd frontend && npm run typecheck` (`tsc --noEmit`) | exit 0 |
| Frontend unit/component tests | `cd frontend && npm test` (Vitest) | **20 passed** (3 files) |
| Frontend production build | `cd frontend && npm run build` | success, 17 routes |
| Alembic migration | `DATABASE_URL=sqlite:///... alembic upgrade head` on a fresh temp DB | applied `0001_initial` cleanly |
| Backend dev server | uvicorn on 127.0.0.1:8000 | started, seeded 75 demo products, `/api/v1/health` 200 |
| Frontend dev server | `next dev -H 127.0.0.1 -p 3000` | started, proxied API calls work |

Browser checks (Chromium preview, demo mode):

- Homepage rendered hero, search bar, demo notice; `/api/v1/home` and `/api/v1/meta` returned 200.
- Natural-language search for "best wireless earbuds under ₹2000 with good bass for calls" returned 6 ranked demo products with live progress stages, summary, sources and synthetic notice.
- Product page `/products/7` rendered AI Verdict, Score Breakdown, Pros & Cons, Specifications, Review Analysis, Price History (Recharts SVG present), Where to Buy, FAQs, Sources and alternatives.
- Login with the seeded shopper account (`Shopper demo` → Sign in) redirected to `/dashboard`, which rendered profile, counts and tabs.
- WiseBot `/assistant` answered "Best wireless earbuds under ₹2,000" with 5 grounded demo picks, reasons, caveats, sources and a synthetic-data note.
- Admin account opened `/admin`, overview stats rendered, "Ranking config" tab rendered the editor.

## Not executed here (must be verified by you)

- `docker compose up --build`, Docker image builds, PostgreSQL (pgvector image), Redis, Celery worker/beat. Docker and Redis were not installed on this machine.
- `alembic upgrade head` against PostgreSQL (only SQLite was exercised).
- Playwright e2e specs (`frontend/tests/e2e/smoke.spec.ts`); Playwright browsers were not installed/run.
- GitHub Actions CI workflow (file authored, not run on GitHub).
- Google OAuth against a real Google Cloud client.
- SMTP email delivery.
- LLM phrasing mode (`AI_PROVIDER=openai`) against a live provider.
- Any real live retail feed (`PRODUCT_FEED_URL`); ingestion was tested with mocked feeds only.

## Completed features

### Backend (`backend/app`)

- **Core**: settings (`core/config.py`), Argon2id/passwords/tokens/cookies (`core/security.py`), auth/guest/CSRF/rate-limit dependencies (`core/deps.py`), Redis-or-memory cache (`core/cache.py`), error shape (`core/errors.py`), mailer (`core/mailer.py`), structured logging (`core/logging.py`).
- **Middleware** (`main.py`): guest cookie before routing, CSRF double-submit enforcement, request ID, security headers, request logging, consistent error handlers, startup schema init + demo/hybrid seeding + in-process alert scheduler.
- **Models** (30+ tables): users, user_profiles, user_preferences, user_sessions, auth_tokens, categories, brands, products, product_variants, product_images, product_specifications, retailers, retailer_offers, product_sources, product_matches, price_history, reviews, review_analysis, ranking_versions, product_scores, search_history, wishlists, wishlist_items, comparisons, comparison_items, price_alerts, notifications, conversations, messages, admin_audit_logs, user_product_views, background_jobs, provider_requests.
- **Providers**: base interface, registry with mode filtering and status, demo catalogue (75 products / 11 categories / 120-day history / generated reviews, one product with suspicious review patterns), generic JSON feed adapter, honest `not_configured` stubs for Amazon PA-API, Flipkart Affiliate and web search.
- **NLP**: English/Hindi/Hinglish parsing (budget formats, category keywords, features, attributes, brands, device brand, use case, typo correction, refinement merge).
- **Matching & ingest**: normalisation, GTIN/model/brand/title similarity, variant-safe matching, duplicate offer merge, source records, review dedupe, ambiguous-match review queue, aggregate recomputation.
- **Ranking**: PickWise Score engine (7 weighted components, Bayesian rating adjustment, neutral missing-evidence handling, evidence confidence, reasons, matched/missed requirements), configurable weights/params, versioned `ranking_versions` + persisted `product_scores`.
- **Review analysis**: rule-based aspect sentiment, pros/cons/complaints, durability/long-term feedback, who should buy/avoid, trust indicators (duplicates, bursts, skew, repetition, low verified ratio), coverage notes, limited-confidence handling.
- **Search pipeline**: provider fan-out with timeouts/concurrency/failure isolation, budget-strict filtering with explained relaxation, filters, 8 sort modes, facets, pagination, summary, sources list; progressive `BackgroundJob` with real stages; SSE stream; suggestions; trending.
- **Products**: full detail payload (16+ UI sections), offers, reviews, analysis, price history (7–365 days, deal labels from observed history), alternatives, score.
- **Compare**: 2–5 products, rows with best index, differences-only rows, recommendation, summary, saved comparisons with share tokens.
- **WiseBot**: recommendation intent, follow-up questions for vague asks, product Q&A grounded in specs/reviews, refusal to invent missing evidence, sources + demo labelling, conversation history, optional LLM phrasing with number grounding guard.
- **Alerts & workers**: price-alert CRUD with immediate evaluation, notifications, email hook, Celery app/tasks (price alerts, catalog refresh, session cleanup), in-process scheduler.
- **Auth & account**: register/login/logout, session cookies + CSRF, email verification, password reset, Google OAuth (implemented, opt-in), profile, preferences, searches, recently viewed, saved comparisons, notifications, export, delete account.
- **Admin**: stats, providers, jobs + run, products, review queue decisions, ranking config versions, categories, users, logs, cache, affiliate config — all role-checked server-side with audit logs.
- **Seed**: idempotent demo users, catalogue, engagement (wishlist/alerts/comparison), ranking version.

### Frontend (`frontend`)

- Next.js 16 App Router + React 19 + Tailwind v4 design system (tokens, dark mode, shadcn-style Button, Input/Select/Textarea/Switch, Badge/Skeleton/Spinner, focus rings), `/api` rewrite proxy to the backend.
- Pages: `/` (home), `/search` (Suspense + progressive job polling, filters/facets, sort, grid/list, pagination, summary/sources), `/products/[id]` (gallery, score breakdown, pros/cons, specs, review analysis, reviews toggle, Recharts price history 7D–1Y, offers, FAQs, sources, product chat, wishlist/compare/alert actions, share), `/compare` (table with best-per-row, differences-only, save/share, summary), `/wishlist`, `/deals`, `/categories`, `/price-tracker`, `/assistant`, `/dashboard` (7 tabs: profile, preferences, alerts, comparisons, activity, notifications, privacy/export/delete), `/admin` (9 tabs), `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`.
- Components: header/footer, theme toggle, search bar (suggestions, recent searches, popular chips, budget selector, voice where supported), product card (grid/list/skeleton), chat panel + floating widget, compare bar (max 5), alerts manager, auth shell, synthetic-data notices, confidence/deal badges, score ring.
- Hooks/stores: TanStack Query auth/meta hooks, Zustand persisted compare (max 5) and recent searches.
- Assets: 12 local category SVG illustrations (demo product images).

### Tests

- Backend (`backend/tests`): `conftest.py`, `test_nlp.py`, `test_matching.py`, `test_ranking.py`, `test_review_analysis.py`, `test_api_search.py`, `test_auth.py`, `test_engagement.py`, `test_chat.py`, `test_admin.py`, `test_ingest.py` — 75 tests, all passing.
- Frontend (`frontend/tests`): `unit/format.test.ts`, `unit/ui-store.test.ts`, `unit/product-ui.test.tsx` — 20 tests passing; `e2e/smoke.spec.ts` — 8 Playwright specs authored (not executed); `vitest.config.ts`, `playwright.config.ts`.

### Delivery / docs

- `backend/alembic.ini`, `backend/migrations/env.py`, `script.py.mako`, `versions/0001_initial_initial_schema.py`.
- `backend/Dockerfile`, `backend/docker-entrypoint.sh`, `backend/.dockerignore`; `frontend/Dockerfile`, `frontend/.dockerignore`; `docker-compose.yml` (db, redis, backend, worker, beat, frontend).
- `.github/workflows/ci.yml`, `.gitignore`, `.env.example`, `README.md`.
- `docs/ARCHITECTURE.md`, `docs/API.md`, `docs/DEPLOYMENT.md`, `docs/INTEGRATIONS.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/COSTS.md`, `docs/FEATURE_CHECKLIST.md`, `PROGRESS.md`.

## Pending features / follow-ups

- Run and verify the Docker Compose stack, PostgreSQL migration, Redis cache and Celery worker/beat on a machine with Docker.
- Install Playwright browsers and execute `frontend/tests/e2e/smoke.spec.ts`; add e2e coverage for wishlist/alert creation and compare save flow.
- Implement a real Amazon PA-API adapter and Flipkart Affiliate adapter (both approval-gated); implement an authorised web search provider if needed.
- Verify Google OAuth and SMTP flows with real credentials; verify the LLM phrasing mode with a real key.
- Optional: embeddings/semantic search (pgvector is available in the DB image but no vector columns exist yet), shared Redis rate limiting, APM/Sentry integration, automated accessibility audit, visual regression tests.
- Remove or change demo accounts and replace `SESSION_SECRET` before any public deployment.

## Known issues and caveats

- Docker, Redis, Celery, PostgreSQL migration, Playwright and GitHub Actions were not run in this environment (see "Not executed here").
- Preview browser tabs that are hidden/not visible pause `requestAnimationFrame`, so server-streamed Suspense content is not revealed until the tab becomes visible; this is a browser background-tab behaviour, not an application bug (content appears normally in a visible tab, verified).
- Backend rate limiting is per-process memory, not shared across replicas.
- Search jobs run in-process; a server restart mid-search leaves the job in `running`.
- Review analysis and NLP are rule-based and English-centric (with Hindi/Hinglish keyword handling); see `docs/KNOWN_LIMITATIONS.md` for the full list.
- `frontend/AGENTS.md` and `frontend/README.md` are leftovers from `create-next-app`; the project README is at the repository root.

## Files created (summary)

- **Backend app**: `app/main.py`; `app/core/{config,security,deps,cache,errors,logging,mailer}.py`; `app/database/{session,seed}.py`; `app/models/{user,catalog,engagement,__init__}.py`; `app/schemas/__init__.py`; `app/providers/{base,registry,demo,demo_data,generic_feed,retailer_stubs}.py`; `app/services/{nlp,matching,catalog,ingest,search_service,compare_service,chat_service,alerts_service,auth_service}.py`; `app/ranking/{config,engine}.py`; `app/ai/{llm,review_analysis}.py`; `app/workers/{celery_app,tasks}.py`; `app/api/v1/{system,auth,search,products,recommendations,compare,chat,wishlist,alerts,account,admin,router}.py`.
- **Backend ops**: `requirements.txt`, `requirements-dev.txt`, `alembic.ini`, `migrations/env.py`, `migrations/script.py.mako`, `migrations/versions/0001_initial_initial_schema.py`, `Dockerfile`, `docker-entrypoint.sh`, `.dockerignore`.
- **Backend tests**: `tests/{conftest,test_nlp,test_matching,test_ranking,test_review_analysis,test_api_search,test_auth,test_engagement,test_chat,test_admin,test_ingest}.py`.
- **Frontend app**: `app/{layout,page,globals.css}`; `app/search/page.tsx`; `app/products/[id]/page.tsx`; `app/compare/page.tsx`; `app/wishlist/page.tsx`; `app/deals/page.tsx`; `app/categories/page.tsx`; `app/price-tracker/page.tsx`; `app/assistant/page.tsx`; `app/dashboard/page.tsx`; `app/admin/page.tsx`; `app/{login,register,forgot-password,reset-password,verify-email}/page.tsx`.
- **Frontend components/hooks/lib/store**: `components/{providers,theme-toggle}.tsx`; `components/layout/{header,footer}.tsx`; `components/ui/{button,card,input,badge}.tsx`; `components/product/{product-ui,product-card}.tsx`; `components/search/search-bar.tsx`; `components/compare/compare-bar.tsx`; `components/chat/{chat-panel,chat-widget}.tsx`; `components/alerts/alerts-manager.tsx`; `components/auth/auth-shell.tsx`; `hooks/use-pickwise.ts`; `lib/{api,format,types,utils}.ts`; `store/ui-stores.ts`; `public/images/*.svg` (12 files).
- **Frontend config/tests**: `next.config.ts`, `vitest.config.ts`, `playwright.config.ts`, `tests/setup.ts`, `tests/unit/*`, `tests/e2e/smoke.spec.ts`, `Dockerfile`, `.dockerignore`.
- **Root**: `docker-compose.yml`, `.env.example`, `.gitignore`, `README.md`, `PROGRESS.md`, `.github/workflows/ci.yml`, `docs/*` (7 documents).

## External credentials required

| Credential | Needed for | Status |
| --- | --- | --- |
| `SESSION_SECRET` | Production sessions | Must be set by operator |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google sign-in | Optional; not set here |
| `AI_PROVIDER` + `AI_API_KEY` (+ base URL/model) | LLM phrasing | Optional; disabled |
| `SMTP_*` | Verification/reset/alert emails | Optional; not set here |
| `PRODUCT_FEED_URL`, `PRODUCT_FEED_API_KEY` | Live product data | Optional; not set here |
| Amazon PA-API credentials | Amazon live adapter | Requires approval + adapter implementation |
| Flipkart affiliate credentials | Flipkart live adapter | Requires approval + adapter implementation |
| `SEARCH_PROVIDER`, `SEARCH_API_KEY` | Web research | Not implemented |
| `REDIS_URL` | Redis cache + Celery | Optional; not available here |

## Verified integrations

- **Demo catalogue provider** — verified in tests and in the running app.
- **Generic JSON feed provider** — verified only against mocked feeds in backend tests (`test_ingest.py`, `test_api_search.py`); no real external feed was contacted.
- **Google OAuth, SMTP, LLM, Amazon, Flipkart, web search** — not verified; see statuses above.

## Next implementation steps

1. On a machine with Docker: `cp .env.example .env`, set `SESSION_SECRET`, run `docker compose up --build`, confirm `alembic upgrade head` on PostgreSQL, check `/api/v1/ready`, run an admin catalogue refresh and a price-alert job, and watch Celery worker/beat logs.
2. Run Playwright: start both servers, `cd frontend && npx playwright install chromium && npm run test:e2e`; fix any selector drift and extend specs to alert creation and compare save.
3. Push to GitHub and confirm the CI workflow passes both jobs.
4. If live data is desired: provide an authorised feed URL, ingest it in `live`/`hybrid` mode, review the admin duplicate queue, and verify mode labels.
5. Before production: set `APP_ENV=production`, `COOKIE_SECURE=true`, strong `SESSION_SECRET`, disable demo seeding, remove demo accounts, configure HTTPS and backups, and decide on Celery vs. single-instance scheduling.
