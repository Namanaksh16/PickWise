# Feature completion checklist

Legend: ✅ implemented and verified in this build (code + tests or executed checks) · 🟡 implemented but not exercised here (needs credentials, Docker, browsers or an external service) · ⬜ not implemented (documented in `docs/KNOWN_LIMITATIONS.md`)

## 1. Product concept and experience

| Item | Status | Notes |
| --- | --- | --- |
| Natural-language shopping search | ✅ | English/Hindi/Hinglish rule-based parser; backend tests |
| Progressive search with real stage labels | ✅ | Background job + polling; SSE endpoint available; verified in browser |
| Homepage (hero, search, trending, deals, categories, under ₹1,000, best value, top rated, recently viewed, personalised, how it works, trust) | ✅ | Viewed in browser |
| Search results page (filters/facets, sorting, grid/list, pagination, summary, sources) | ✅ | Verified in browser with an earbuds query |
| Product details page (16 sections incl. score, review analysis, price history, offers, FAQs, chat) | ✅ | Verified in browser; Recharts chart rendered |
| Product comparison (up to 5, differences-only, best-per-row, summary, recommendation, share/save) | ✅ | Backend tests + UI implemented |
| Wishlist | ✅ | Backend tests; visible in browser for demo user |
| Deals page and categories page | ✅ | Implemented on live API |
| Price tracker (alerts CRUD, met status, pause, edit, delete) | ✅ | Backend tests (including price-drop notification) + UI |
| WiseBot assistant (general + product Q&A) | ✅ | Verified in browser; backend tests cover grounding, follow-ups, no invented specs |
| Guest search/compare/chat without login | ✅ | Auth not required for those routes; guest cookie history |
| Responsive layout, loading/empty/error states, dark mode | 🟡 | Implemented; viewed at desktop and narrow width; no automated multi-viewport suite |
| Accessibility (labels, roles, keyboard, focus rings) | 🟡 | Implemented on key flows; no formal WCAG audit |

## 2. AI, ranking and intelligence

| Item | Status | Notes |
| --- | --- | --- |
| Query understanding (budget, category, features, attributes, brands, use case, device brand) | ✅ | `tests/test_nlp.py` |
| Conversational refinement / follow-up questions | ✅ | `test_chat.py` |
| Typo correction and suggestions | ✅ | Parser + `/search/suggestions`; UI dropdown |
| Product matching and normalisation | ✅ | `test_matching.py` (duplicates merge, variants kept separate) |
| Review analysis (sentiment, aspects, pros/cons, complaints, durability) | ✅ | `test_review_analysis.py` |
| Review trust detection (duplicate text, burst timing, skew, repetition) | ✅ | Demo product `Zebronics Zeb-Splash` exercises it |
| PickWise Score with transparent, versioned weights | ✅ | `test_ranking.py`, `test_admin.py` |
| Bayesian rating adjustment + evidence confidence separation | ✅ | Tests cover insufficient reviews → limited confidence |
| Personalised recommendations | ✅ | Rule-based from searches/wishlist/alerts/preferences; onboarding state for new users |
| LLM phrasing layer with number grounding | 🟡 | Code implemented, disabled by default; not exercised against a live provider |
| Embeddings / semantic search | ⬜ | Reserved env vars only; pgvector-ready DB image |

## 3. Data and providers

| Item | Status | Notes |
| --- | --- | --- |
| Demo mode with ≥50 labelled synthetic products | ✅ | 75 products, 11 categories, labelled throughout |
| Live mode never shows synthetic data | ✅ | Mode filters + `tests/test_api_search.py`; synthetic seeding skipped in live |
| Hybrid mode shows both with labels | ✅ | Mode queries include both, `is_synthetic` labels preserved |
| Provider registry with status reporting | ✅ | Demo, feed, retailer stubs; `/meta`, admin providers |
| Provider timeouts, concurrency, failure isolation | ✅ | `test_api_search.py` (failing provider does not break search) |
| Generic JSON product feed (live adapter) | ✅ | Mocked feed ingestion tested; real external feed not available here |
| Amazon PA-API adapter | ⬜ | Honest `not_configured` stub; needs approval + real adapter |
| Flipkart Affiliate adapter | ⬜ | Honest `not_configured` stub; needs approval + real adapter |
| Web search provider | ⬜ | Honest `not_configured` stub |
| Duplicate review de-duplication on ingest | ✅ | `test_ingest.py` |
| Admin review queue for ambiguous matches (merge/reject) | ✅ | `test_admin.py` |

## 4. Accounts and personalisation

| Item | Status | Notes |
| --- | --- | --- |
| Registration, login, logout, sessions (Argon2id, HttpOnly cookies) | ✅ | `test_auth.py`; verified in browser |
| CSRF protection | ✅ | Tested (missing token rejected) |
| Email verification and password reset flows | ✅ | Tested using dev token URLs (no SMTP) |
| Google OAuth | 🟡 | Implemented (state cookie, code exchange, account linking); not tested against Google |
| RBAC admin protection | ✅ | 401/403 tested; blocked state visible in UI |
| Profile, preferences (brands, retailers, sizes, budgets, notifications) | ✅ | API + dashboard UI |
| Wishlist, recent searches, browsing history, saved comparisons | ✅ | APIs + dashboard |
| Price alerts + in-app notifications | ✅ | `test_engagement.py` covers price drop → notification |
| Email notification delivery | 🟡 | Code path exists in mailer/alerts; requires SMTP |
| Data export and account deletion | ✅ | API + dashboard privacy tab (deletion cascades personal data) |
| Rate limiting | ✅ | Auth/chat/search/API buckets (in-memory per process) |

## 5. Admin dashboard

| Item | Status | Notes |
| --- | --- | --- |
| Users (total, active, new, verified), search analytics, top queries/categories | ✅ | `/admin/stats`, overview tab; rendered in browser |
| Catalog counts, providers health, failed requests, API usage, estimated API cost | ✅ | Admin providers tab + stats |
| Background jobs + run job now | ✅ | Jobs tab, `price_alerts` and `refresh_catalog` |
| Cache statistics, data freshness | ✅ | Stats + `/admin/cache` |
| Product management | ✅ | List/search + activate/deactivate |
| Category management | ✅ | List, edit description/criteria, create API |
| Ranking weight and review-confidence configuration | ✅ | New version on save, params include priors/penalties; tested |
| Affiliate configuration disclosure | ✅ | Read-only endpoint stating no ranking influence |
| User management (role, active) | ✅ | Self-demotion blocked; tested |
| Audit logs and provider failures | ✅ | Written on admin mutations; logs tab |

## 6. Engineering and delivery

| Item | Status | Notes |
| --- | --- | --- |
| Normalised schema + Alembic initial migration | ✅ | 30+ tables; migration generated and applied on SQLite |
| PostgreSQL (pgvector image), Redis, Celery worker + beat, Docker Compose | 🟡 | Authored; **not executed** (no Docker/Redis on build machine) |
| Frontend + backend Dockerfiles, health checks | 🟡 | Authored; not built/run here |
| CI workflow (backend tests; frontend lint, typecheck, tests, build) | 🟡 | Workflow authored; not run on GitHub here |
| Backend tests | ✅ | 75 passed (`pytest -q`) |
| Frontend unit/component tests | ✅ | 20 passed (Vitest + Testing Library) |
| Playwright e2e specs | 🟡 | 8 specs authored; not executed (browsers not installed) |
| API docs, architecture (Mermaid), deployment, integrations, limitations, costs | ✅ | `docs/` |
| `.env.example`, README, PROGRESS.md, feature checklist | ✅ | This file set |
| Monitoring config | 🟡 | Health/readiness endpoints, container health checks, structured logs, admin monitoring; external APM/Sentry not integrated |
| Backup instructions | ✅ | `docs/DEPLOYMENT.md` |
| HTTPS guidance | ✅ | `docs/DEPLOYMENT.md` |

## Scenario tests required by the specification

| # | Scenario | Where covered | Status |
| --- | --- | --- | --- |
| 1 | Search earbuds under ₹2,000 | `test_api_search.py`, browser check | ✅ |
| 2 | Products above strict budget excluded | `test_api_search.py` | ✅ |
| 3 | Duplicate retailer listings merged | `test_ingest.py`, `test_matching.py` | ✅ |
| 4 | Different variants not merged | `test_matching.py` | ✅ |
| 5 | Failed provider does not break search | `test_api_search.py` | ✅ |
| 6 | Save product to wishlist | `test_engagement.py`, browser (demo wishlist) | ✅ |
| 7 | Compare three products | `test_engagement.py` | ✅ |
| 8 | Price drop triggers notification | `test_engagement.py` | ✅ |
| 9 | AI does not invent missing specs | `test_chat.py` | ✅ |
| 10 | Insufficient reviews → limited confidence | `test_review_analysis.py`, `test_ranking.py` | ✅ |
| 11 | Unauthorised users cannot access admin | `test_auth.py`, `test_admin.py` | ✅ |
| 12 | Live mode never displays synthetic data | `test_api_search.py` | ✅ |
