# Architecture

## System overview

```mermaid
flowchart LR
    subgraph Client
        B[Browser<br/>Next.js 16 App Router + React 19]
    end

    subgraph Edge["Next.js server"]
        R[/api/* rewrite proxy<br/>+ static assets/]
    end

    subgraph Backend["FastAPI backend (single process)"]
        MW[Middleware<br/>guest cookie, CSRF, logging, security headers]
        API[/api/v1 routers/]
        SVC[Services<br/>NLP, search pipeline, catalog, compare, chat, alerts, auth, ingest]
        RANK[Ranking engine<br/>PickWise Score + versions]
        NLP[Review analysis + trust checks]
        PROV[Provider registry<br/>demo, JSON feed, retail stubs]
        JOBS[BackgroundJob runner<br/>search progress, admin jobs]
        INLINE[In-process alert scheduler]
    end

    subgraph Data
        PG[(PostgreSQL 16 / SQLite in local dev)]
        RD[(Redis optional<br/>cache + Celery broker)]
    end

    subgraph Workers
        CW[Celery worker]
        CB[Celery beat]
    end

    B --> R --> MW --> API --> SVC
    SVC --> RANK
    SVC --> NLP
    SVC --> PROV
    SVC --> JOBS
    SVC --> PG
    SVC --> RD
    INLINE --> PG
    CW --> PG
    CW --> RD
    CB --> RD
    PROV -. HTTPS .-> EXT[Permitted external providers<br/>configured JSON feed]
```

### Key design choices

1. **One origin for the browser.** The Next.js server rewrites `/api/:path*` to `BACKEND_URL`. Session cookies are therefore first-party on the frontend origin, and CORS is only needed for direct API access.
2. **Synchronous SQLAlchemy with thread-offloaded providers.** The API is simple to reason about; provider HTTP calls run concurrently in a `ThreadPoolExecutor` with per-request timeouts. A failing provider is recorded in `provider_requests` and never breaks the search.
3. **Progressive search as a real job.** `POST /search/natural` creates a `background_jobs` row and runs the pipeline in a worker thread, updating real stage statuses (`understanding → searching → comparing → analyzing → ranking → preparing`). The UI polls `/search/status/{job_id}`; `/search/stream/{job_id}` exposes the same progress as Server-Sent Events. No artificial delays are used.
4. **Ranking is a pure, versioned calculation.** `ranking_versions` stores weights and parameters. Scores are recomputed deterministically and snapshotted in `product_scores`. Admins create a new version instead of editing history; every change is written to `admin_audit_logs`.
5. **Evidence honesty is structural.** Missing inputs score a neutral value and lower `evidence_confidence`. Synthetic products, offers, reviews and analyses carry `is_synthetic` flags from ingestion to the UI, and every product query is filtered by data mode.
6. **Graceful Redis fallback.** With `REDIS_URL` set, the cache uses Redis and Celery can run scheduled jobs. Without it, an in-memory TTL cache is used and the in-process scheduler evaluates price alerts.
7. **Demo and live are separated at the data layer.** `DATA_MODE=demo` shows only synthetic products, `live` only non-synthetic, `hybrid` both with labels. Synthetic seeding is skipped in live mode.

## Backend module layout

| Path | Responsibility |
| --- | --- |
| `app/core/config.py` | Pydantic settings from env / `.env` |
| `app/core/security.py` | Argon2id hashing, tokens, cookie helpers, CSRF constants |
| `app/core/deps.py` | Auth/guest/CSRF/rate-limit FastAPI dependencies |
| `app/core/cache.py` | Redis or in-memory TTL cache |
| `app/core/errors.py` | Consistent `{error:{code,message,details}}` shape |
| `app/models/` | SQLAlchemy models (users, catalog, engagement) |
| `app/schemas/` | Pydantic request bodies |
| `app/providers/` | Provider interface, registry, demo catalogue, generic feed, retail stubs |
| `app/services/nlp.py` | English/Hindi/Hinglish query parsing, refinement merge |
| `app/services/matching.py` | Normalisation, similarity, variant-safe matching |
| `app/services/ingest.py` | Listing upsert, offer merge, review dedupe, aggregates |
| `app/services/catalog.py` | Snapshots, serialisation, ranking persistence, price history |
| `app/services/search_service.py` | Search pipeline, filtering, sorting, facets, jobs, SSE |
| `app/services/compare_service.py` | Comparison rows, best-per-row, summary, recommendation |
| `app/services/chat_service.py` | WiseBot intent routing, grounded replies, follow-ups |
| `app/services/alerts_service.py` | Alert evaluation, notifications |
| `app/services/auth_service.py` | Registration, sessions, reset/verify, Google OAuth exchange |
| `app/ranking/` | Default weights, score components, explanations |
| `app/ai/` | Rule-based review analysis, optional LLM phrasing with grounding guard |
| `app/workers/` | Celery app and tasks (price alerts, catalog refresh, session cleanup) |
| `app/api/v1/` | Routers: system, auth, search, products, recommendations, compare, chat, wishlist, alerts, account, admin |

## Search pipeline

1. **Parse** the query into budget, category, attributes, features, brands, use case, intent and language (`nlp.parse_query`).
2. **Gather** candidates from the active providers for the mode (demo catalogue, configured feed, stubs report "not configured"). Each call is timeout-bounded and failures are isolated.
3. **Normalise & match** listings against existing products: exact GTIN/model, brand + title similarity, variant attributes. Clear duplicates merge into one product with multiple offers; ambiguous matches go to `product_matches` with status `pending` for admin review.
4. **Price comparison**: each offer's `total_cost = price + shipping`; cheapest in-stock offer drives the card price.
5. **Review analysis**: ensure a cached `review_analysis` exists for each candidate; apply trust indicators.
6. **Rank** with the active `ranking_version` and category baseline.
7. **Filter** strictly by budget and user filters; relax only when flagged (e.g. price) and explain the relaxation in `relaxed_note`.
8. **Facet & paginate**, then build the summary that names the top pick, score, confidence, sources searched and unconfigured providers.

## PickWise Score

Default weights (normalised to 1.0, configurable in admin):

| Component | Weight | Evidence used |
| --- | --- | --- |
| Adjusted rating | 0.20 | Bayesian-adjusted rating (`m = 25` prior toward category average) |
| Review quantity | 0.10 | Log-scaled rating count |
| Review sentiment | 0.15 | Aspect/pros/cons analysis with complaint penalty and trust adjustment |
| Value for money | 0.20 | Price vs. category median, rating, evidence confidence |
| Requirement match | 0.20 | Parsed features/use case matched against product features/specs |
| Reliability | 0.10 | Warranty, returns, brand track record proxies, stock |
| Expert assessment | 0.05 | Only if an evidence-backed expert score is indexed |

Final score is `100 × Σ(weight × component_score)`. Missing evidence → component score 0.5, `evidence: false`, lower `evidence_confidence` (displayed separately). Explanations list matched/missed requirements and missing evidence.

## Data model (ERD)

```mermaid
erDiagram
    users ||--|| user_profiles : has
    users ||--|| user_preferences : has
    users ||--o{ user_sessions : opens
    users ||--o{ auth_tokens : receives
    users ||--o{ search_history : searches
    users ||--o{ wishlists : owns
    wishlists ||--o{ wishlist_items : contains
    users ||--o{ comparisons : saves
    comparisons ||--o{ comparison_items : includes
    users ||--o{ price_alerts : tracks
    users ||--o{ notifications : receives
    users ||--o{ user_product_views : views
    users ||--o{ conversations : chats
    conversations ||--o{ messages : contains
    users ||--o{ admin_audit_logs : performs

    categories ||--o{ products : classifies
    brands ||--o{ products : manufactures
    products ||--o{ product_variants : has
    products ||--o{ product_images : has
    products ||--o{ product_specifications : has
    products ||--o{ retailer_offers : listed_as
    retailers ||--o{ retailer_offers : publishes
    products ||--o{ product_sources : sourced_from
    products ||--o{ reviews : has
    products ||--o| review_analysis : summarised_by
    products ||--o{ price_history : tracked_by
    products ||--o{ product_scores : scored_as
    products ||--o{ product_matches : "matched with"
    ranking_versions ||--o{ product_scores : versions

    wishlist_items }o--|| products : references
    comparison_items }o--|| products : references
    price_alerts }o--|| products : references
    user_product_views }o--|| products : references
    reviews }o--|| retailer_offers : optional
    price_history }o--|| retailer_offers : optional

    users { int id PK string email string role bool email_verified }
    products { int id PK string slug string name bool is_synthetic bool is_active float lowest_price float average_rating }
    retailer_offers { int id PK int product_id FK int retailer_id FK float price float shipping_cost bool in_stock bool is_synthetic string url }
    reviews { int id PK int product_id FK int rating string text string source string dedupe_hash bool is_synthetic }
    review_analysis { int id PK int product_id FK float positive_ratio json aspects string trust_level json trust_indicators }
    ranking_versions { int id PK string version json weights json params bool is_active }
    product_scores { int id PK int product_id FK int ranking_version_id FK float total_score float evidence_confidence json components }
```

Standalone operational tables: `background_jobs` (progress/result for jobs), `provider_requests` (latency, status, errors per provider call), `admin_audit_logs`.

## Authentication and security

- Passwords hashed with **Argon2id**. Session cookie `pw_session` is HttpOnly, SameSite=Lax, `Secure` when `COOKIE_SECURE=true` or production.
- **CSRF**: double-submit cookie `pw_csrf` + `X-CSRF-Token` header on unsafe methods when a session exists; login/register/forgot/reset/verify/OAuth callback are exempt.
- **Guest cookie** `pw_guest` enables anonymous history before sign-in.
- **RBAC**: admin routes use `require_admin` on the server; non-admin sessions receive 403.
- Rate limiting per IP for auth, chat and API buckets. Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`) and request IDs on every response.
- OAuth state cookie with constant-time comparison; redirect URLs restricted to `FRONTEND_URL`.

## Frontend architecture

| Path | Purpose |
| --- | --- |
| `app/` | Pages: `/`, `/search`, `/products/[id]`, `/compare`, `/wishlist`, `/deals`, `/categories`, `/price-tracker`, `/assistant`, `/dashboard`, `/admin`, auth pages |
| `components/ui` | Button, Card, Input/Select/Textarea/Switch, Badge/Skeleton/Spinner |
| `components/product` | Product card, score ring, confidence/deal badges, price block |
| `components/search` | Natural-language search bar (suggestions, recent, voice, budget) |
| `components/chat` | ChatPanel and floating ChatWidget |
| `components/compare`, `components/alerts`, `components/auth` | Compare bar, alerts manager, auth shell |
| `lib/api.ts` | Fetch wrapper with JSON errors and automatic CSRF header |
| `store/ui-stores.ts` | Zustand persisted compare list (max 5) and recent searches |
| `hooks/use-pickwise.ts` | Auth and meta queries |
| `tests/unit`, `tests/e2e` | Vitest + Testing Library tests, Playwright specs |

State strategy: TanStack Query owns server state (products, alerts, dashboard data); Zustand holds local-only UI state; forms use React Hook Form with Zod schemas. Loading, empty, error and success states exist on every data view. Theme is system/light/dark via `next-themes`.
