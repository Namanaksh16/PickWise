# Known limitations

This file records what PickWise does **not** do yet, and where its behaviour is deliberately bounded. It is kept in sync with `PROGRESS.md`.

## Data sources and integrations

- **No live retailer integration is enabled by default.** Without `PRODUCT_FEED_URL`, the only catalogue is the synthetic demo data (demo/hybrid mode). In `live` mode with no configured provider the app honestly shows zero products.
- **Amazon PA-API, Flipkart Affiliate API and web search are stubs.** They report `not_configured`; no endpoints are called. Implementing them requires programme approval and real adapters.
- **No web scraping** of retailer sites. No scraping, crawling or HTML parsing is implemented.
- **Affiliate links are not rewritten.** Offer URLs open exactly as supplied by the provider (rel="nofollow sponsored" is set). Affiliate tag injection, sponsored placements and commission reporting are not implemented; `GET /admin/affiliate-config` reports them as disabled.
- **No price comparison across arbitrary retailers** beyond what a feed provides as separate offers.
- **Demo data is synthetic** and generated deterministically (75 products, 11 categories, 2–3 demo retailers, 120-day price history, 9–14 generated review texts per product). It must not be treated as real product or price information.

## Language and search

- **Currencies**: INR-first. The parser recognises ₹/Rs/INR and "k" shorthand. Multi-currency support and international markets are not implemented (country defaults to IN; prices are formatted as INR in the UI).
- **NLP is rule-based** for English, Hindi and Hinglish keywords. It handles common budget formats, categories, features, attributes and brand filters. Unusual phrasing, mixed scripts, regional synonyms not in the category keyword lists, or complex negation can be misparsed.
- **Semantic/vector search is not implemented.** `EMBEDDING_MODEL` and the pgvector-ready image exist for future work only.
- **Typo correction** is limited to known brand/category/keyword vocabulary.
- **Voice search** depends on the browser's Web Speech API; unsupported browsers show an explanatory message.
- **Progressive search jobs** run in a background thread inside the API process and store progress in the database. They are not distributed; if the process restarts mid-search the job stays `running`. The UI polls status; SSE is available but not used by default.
- **Facets** are computed over the current result set (up to the pipeline's candidate limit), not over the full catalogue.

## Ranking and review analysis

- **Reviews analysed are limited** to indexed review texts (9–14 per demo product; whatever a feed supplies for live products). Retailer `rating_count` is reported separately and is **not** assumed to equal analysed reviews. Bayesian adjustment mitigates small samples, but sentiment precision depends on text volume.
- **Review analysis is rule-based and English-centric**, using a lexicon and phrase patterns. Aspect detection, complaint clustering, durability/long-term extraction and trust signals (duplicate text, burst dates, rating skew, repetitive wording) are heuristic, not ML models.
- **Review trust indicators are signals, not verdicts.** They lower confidence and are shown explicitly; they do not remove reviews.
- **Expert assessment** only scores above neutral when an `expert_score` with an `expert_source` is present (demo products may include a synthetic one). No external expert sources are fetched.
- **Value for money** compares price against category peers and rating; it is not a true market-price index.
- **Personalised recommendations** use recent searches, wishlist categories, price alerts and saved preferences. They are rule-based (most frequent category, budget cap, preferred brands/features), not collaborative filtering or ML.
- **Ranking weight changes** apply to subsequent score computations and are versioned; historical `product_scores` rows remain tagged with the version that produced them. Re-scoring history is not backfilled.

## WiseBot assistant

- **Default mode is deterministic and rule-based.** With `AI_PROVIDER=none`, replies come from templates and computed facts.
- **LLM layer is phrasing-only** and optional. It is grounded by a number check against source data, but an external provider's terms, latency, cost and data-processing implications are yours to manage.
- **No tool-calling / autonomous browsing** and no multi-turn long-term memory beyond the stored conversation context (parsed query refinement for the active conversation).
- Rate limited (default 40 messages/minute/IP).

## Accounts and security

- **Demo accounts are seeded** in demo/hybrid mode with published passwords. They must be removed or changed before any public deployment.
- **Email delivery** needs SMTP. Without it (non-production), verification/reset links appear in API responses and the UI — this is a development aid and is suppressed when `APP_ENV=production`.
- **Google OAuth** is implemented but not exercised against Google in this build (no credentials). Verify redirect URIs in your own environment.
- **Rate limiting** is in-process memory per API instance (not shared via Redis); it is a basic limiter, not a WAF.
- **CSRF** uses double-submit cookies. Keep the frontend and API on the same site (the provided Next.js proxy does this) or configure CORS and `SameSite` carefully.
- **Admin role management** is limited to changing a user's role/active flag in the admin UI; there is no invitation flow or self-service admin creation.
- **No multi-factor authentication, social login other than Google, or password-breach checking.**

## Persistence, operations and infrastructure

- **Docker Compose was not run on the build machine** (no Docker available). Dockerfiles, compose services, Celery configuration and Alembic migration were authored carefully, and the migration was generated and applied against SQLite in verification, but the containerised PostgreSQL + Redis + Celery path is unverified here.
- **SQLite vs PostgreSQL:** automated backend tests ran on SQLite. SQLAlchemy models and the Alembic migration target PostgreSQL in production, but no PostgreSQL-specific test run was executed. JSON columns and standard types are used; no PostgreSQL-only features are required.
- **Background jobs** (price alerts, catalogue refresh, session cleanup) exist both as Celery tasks and as an in-process scheduler. Running the in-process scheduler alongside Celery is redundant (safe but wasteful); running multiple API replicas multiplies the in-process scheduler.
- **Redis cache** falls back to per-process memory when `REDIS_URL` is absent; admin cache stats then reflect only that process.
- **No file storage / uploads.** Avatars are external URLs.
- **No observability stack** (metrics, tracing, error tracking) is bundled; structured request logs and admin stats are provided.
- **Session cleanup** relies on the scheduled task; expired sessions are also treated as invalid at lookup time.
- **Price alert checks** run on a schedule (default 30 minutes in-process; Celery beat every 15 minutes). Price changes between checks are detected at the next check, not in real time. Email notifications require SMTP and the user's notification preference; in-app notifications are always recorded.
- **Deal labels** are based only on stored price observations (e.g., 90-day average and low); a product with no history gets a neutral "not enough history" label rather than a fabricated deal.

## Frontend

- **Product imagery** uses local placeholder SVGs (category icons) in demo mode; live products use the `image_url` from the feed. No image optimisation service for remote images (`next/image` remote patterns are not configured; plain `<img>` with fallback is used).
- **Bundle size** includes Recharts, Framer Motion and Lucide; route-level code splitting is provided by Next.js, but no manual bundle tuning was done.
- **Accessibility** includes semantic landmarks, labels, keyboard-operable controls, focus rings and aria attributes on key components; no full WCAG audit or screen-reader testing was performed.
- **E2E tests** (Playwright specs in `frontend/tests/e2e`) were written but not executed in this environment (no installed browsers/run). Unit/component tests were executed with Vitest.
- **Dark mode** follows system preference with a toggle; default theme is system.
- **Search results page** displays up to 12 items per page with pagination; infinite scroll is not implemented.

## Testing gaps

- External providers are mocked in backend tests; no real third-party API was called.
- No load, performance or security-penetration testing was performed.
- Responsive layouts were manually viewed in the browser at a narrow width during development; no automated visual regression or multi-viewport test suite exists.
