# API reference

Base URL: `/api/v1` (dev backend: `http://localhost:8000/api/v1`; through the frontend origin: `http://localhost:3000/api/v1`).
Interactive OpenAPI docs: `/api/docs` (Swagger UI) and `/api/redoc`; schema at `/api/openapi.json`.

## Conventions

- **JSON** request and response bodies (UTF-8).
- **Errors** always use one shape:
  ```json
  { "error": { "code": "validation_error", "message": "Invalid request data", "details": [{ "field": "email", "message": "..." }] } }
  ```
  Common codes: `unauthorized` (401), `forbidden` (403), `not_found` (404), `conflict` (409), `rate_limited` (429), `validation_error` (422), `csrf_invalid` (403), `not_configured` (503).
- **Auth**: session cookie `pw_session` (HttpOnly, SameSite=Lax). `GET /auth/me` returns `{authenticated:false,user:null}` for guests instead of 401.
- **CSRF**: when a session cookie is present, unsafe methods (POST/PATCH/PUT/DELETE) must echo the `pw_csrf` cookie in the `X-CSRF-Token` header. Login, register, forgot/reset password, verify email and Google callback are exempt. The frontend `lib/api.ts` does this automatically.
- **Guest history**: a `pw_guest` HttpOnly cookie is issued on the first request so anonymous recently-viewed / search history works.
- **Currency**: INR by default. Prices are stored and returned as numbers; `total_cost = price + shipping_cost`.
- **Synthetic data**: demo products, offers, reviews and analyses have `is_synthetic: true` and `data_mode: "synthetic"` / mode notices in responses.
- **Data modes**: `demo` returns synthetic only; `live` returns non-synthetic only; `hybrid` returns both with labels.

## System

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/health` | Liveness: `{status, app, env, data_mode, time}`. |
| GET | `/ready` | Readiness: database check, cache backend, configured providers. |
| GET | `/meta` | Data mode, synthetic notice, provider statuses, categories, popular queries, feature flags (`google_oauth`, `ai_enabled`, `smtp_configured`, `max_compare`). |
| GET | `/home` | Homepage sections: trending, today's deals, under ₹1,000, best value, top rated, categories, trending searches, providers, total products. |

## Auth (`/auth`)

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| POST | `/register` | `{email, password, full_name?}` | Password ≥ 8 chars with upper, lower and a number. Creates session; in non-production without SMTP returns `dev_verification_url`. |
| POST | `/login` | `{email, password}` | Sets session + CSRF cookies. |
| POST | `/logout` | — | Requires CSRF. Clears cookies and ends session. |
| GET | `/me` | — | `{authenticated, user, preferences?}`. |
| PATCH | `/me` | `{full_name?, avatar_url?, bio?}` | Profile update (also `/account/profile`). |
| POST | `/forgot-password` | `{email}` | Always returns the same message; returns `dev_reset_url` when SMTP is missing and not production. |
| POST | `/reset-password` | `{token, password}` | Single-use, time-limited token. |
| POST | `/verify-email` | `{token}` | Verifies email. |
| POST | `/resend-verification` | — | Auth required; returns `dev_verification_url` in dev without SMTP. |
| GET | `/google` | — | 302 to Google consent screen; 503 `not_configured` when credentials are absent. |
| GET | `/google/callback` | `code`, `state` | Validates state cookie, exchanges code, creates session, redirects to `FRONTEND_URL/dashboard`. |

## Search (`/search`)

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/natural` | Body `{query, filters?, sort?, page?, page_size?}`. Creates a background job, returns `{job_id, status}`. Poll `/status/{job_id}`. |
| GET | `/status/{job_id}` | `{job_id, status: queued\|running\|done\|failed, progress:{stages:[{key,label,status,at}], current}, error, result}`. `result` is the full search response when done. |
| GET | `/stream/{job_id}` | Server-Sent Events with progress updates until completion. |
| GET | `` | Synchronous search: `q?`, `category?`, `sort?`, `page?`, `page_size?` plus filters: `brands` (csv), `stores` (csv), `min_price`, `max_price`, `min_rating`, `min_score`, `min_discount`, `in_stock`, `colour`, `size`, `material`, `features` (csv). |
| GET | `/suggestions?q=` | Typo-corrected query suggestions. |
| GET | `/trending` | Trending search queries (last 14 days). |

**Sort values:** `best`, `value`, `price_asc`, `price_desc`, `rating`, `most_reviewed`, `discount`, `match`.

**Search response (key fields):** `parsed` (budget, category, features, use_case, brands, device_brand, keywords, intent, language, corrected_query), `results` (product cards), `total`, `page`, `pages`, `facets`, `summary`, `sources` (status per provider, including `not_configured` stubs), `relaxed_filters`, `relaxed_note`, `ranking_version`, `ranking_weights`, `budget`, `data_mode`, `synthetic_notice`, `took_ms`.

The pipeline enforces strict budgets: products whose `total_cost` exceeds the parsed maximum are excluded. If no product matches, the response explains why and proposes relaxing filters; it never pads results with over-budget items unless explicitly flagged in `relaxed_note`.

## Products (`/products`)

| Method | Path | Notes |
| --- | --- | --- |
| GET | `` | List with `category?`, `q?`, `sort?`, `page?`, `page_size?`. |
| GET | `/{id_or_slug}` | Full product detail: offers, specifications, variants, review analysis, price history, deal, score explanation, AI verdict, pros/cons, feature ratings, FAQs, sources, similar products, better alternatives, share path. Records a view. |
| GET | `/{id}/offers` | Offers sorted by availability then total cost. |
| GET | `/{id}/reviews?page=&page_size=` | Indexed review texts (paginated). |
| GET | `/{id}/analysis` | Review analysis. |
| GET | `/{id}/price-history?days=1..365` | Series, per-retailer series, deal analysis, note. |
| GET | `/{id}/alternatives?limit=` | Better alternatives and similar products. |
| GET | `/{id}/score` | Score components, explanation, active weights/version, stored score metadata. |

## Recommendations (`/recommendations`)

| Method | Path | Notes |
| --- | --- | --- |
| POST | `` | Body `{query?, category?, max_price?, min_price?, features?, use_case?, brands?, limit?, conversation_context?}`. |
| GET | `/personalized` | Auth required for personalised results. Returns `{onboarding, results, basis, summary?}` built from searches, wishlist, alerts and preferences. Guests/empty profiles get `onboarding: true` with guidance. |

## Compare (`/compare`)

| Method | Path | Notes |
| --- | --- | --- |
| POST | `` | Body `{product_ids: [2..5 ids], query?, save?, title?}`. Returns products, rows (`key,label,values,best_index,lower_is_better`), `differences_only_rows`, recommendation (`best_overall`, `best_budget`, `best_premium`, `best_for_requirements`), summary, data mode. `save: true` requires auth. |
| GET | `/{share_token_or_id}` | Loads a saved comparison and its share path. |

## WiseBot (`/chat`)

| Method | Path | Notes |
| --- | --- | --- |
| POST | `` | Body `{message, conversation_id?, product_id?}`. Returns `{conversation_id, reply, products, suggestions, context, sources?, data_mode?, parsed?, ai_used, starter_questions, relaxed_note?}`. Rate limited. |
| GET | `/history?conversation_id=` | Conversations for the signed-in user or guest session, with messages. |
| DELETE | `/{conversation_id}` | Deletes an owned conversation. |

Behaviour: asks a follow-up when the request is vague; ranks products for recommendations; answers product questions only from indexed specs/reviews and explicitly states when evidence is missing; always lists sources searched; labels synthetic demo results.

## Wishlist (`/wishlist`) — auth required

| Method | Path | Notes |
| --- | --- | --- |
| GET | `` | `{wishlist_id, name, items, total}`. |
| POST | `` | `{product_id}` (201). 409 `already_in_wishlist` if present. |
| DELETE | `/{product_id}` | Remove. |

## Price alerts (`/alerts`) — auth required

| Method | Path | Notes |
| --- | --- | --- |
| GET | `` | Alerts with product snapshot, `met` flag, last checked/triggered timestamps. |
| POST | `` | `{product_id, target_price}` (201). 409 `alert_exists` for duplicates. Evaluates immediately and can trigger a notification. |
| PATCH | `/{alert_id}` | `{target_price?, is_active?}`. |
| DELETE | `/{alert_id}` | Delete. |

## Account (`/account`) — auth required unless noted

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/summary` | User, preferences, counts (wishlist, alerts, comparisons, searches, unread notifications). |
| PATCH | `/profile` | `{full_name?, avatar_url?, bio?}`. |
| PATCH | `/preferences` | Preferred brands/retailers, sizes map, budget min/max, currency, country, notification switches. |
| GET | `/searches?limit=` | Recent unique searches (user or guest session). |
| DELETE | `/searches` | Clears the user's search history. |
| GET | `/recently-viewed?limit=` | Recently viewed products (user or guest session). |
| POST | `/viewed/{product_id}` | Records a view. |
| GET | `/comparisons` | Saved comparisons with `compare_path`. |
| DELETE | `/comparisons/{id}` | Delete a saved comparison. |
| GET | `/notifications?unread_only=` | Notifications and unread count. |
| PATCH | `/notifications/{id}/read` | Mark one read. |
| POST | `/notifications/read-all` | Mark all read. |
| GET | `/export` | JSON export of profile, preferences, wishlist, comparisons, alerts, search history and notifications. |
| DELETE | `` | Permanently deletes the account and personal data, clears cookies. |

## Admin (`/admin`) — role `admin` required (403 otherwise; 401 for guests)

All mutating actions write to `admin_audit_logs`.

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/stats` | Users, searches, catalog counts, provider failures, job status, cache stats, data freshness, estimated API cost note. |
| GET | `/providers` | Provider statuses, active providers for mode, 30-day usage, recent errors. |
| GET | `/jobs` | Recent background jobs and worker configuration. |
| POST | `/jobs/run` | `{job_type: "price_alerts" \| "refresh_catalog"}`. Runs now and records the result. |
| GET | `/products?q=&page=&page_size=` | Product list for management. |
| PATCH | `/products/{id}` | Update editable fields (e.g. `is_active`). |
| GET | `/review-queue` | Pending ambiguous product matches. |
| PATCH | `/review-queue/{match_id}` | `{decision: "merge" \| "reject"}`. Merge moves offers/sources/reviews to product A and removes B. |
| GET | `/ranking-config` | Active weights/params and version history. |
| PATCH | `/ranking-config` | `{weights?, params?, description?}`. Normalises weights, validates allowed keys/params, creates a new active version. |
| GET | `/categories` | Categories with product counts. |
| POST | `/categories` | Create category. |
| PATCH | `/categories/{id}` | Update category (name, slug, description, icon, keywords, criteria, average rating). |
| GET | `/users?page=&page_size=` | User list. |
| PATCH | `/users/{id}` | `{role?, is_active?}`. Admins cannot demote/disable themselves. |
| GET | `/logs?limit=` | Admin audit log and recent provider failures. |
| GET | `/cache` | Cache statistics. |
| GET | `/affiliate-config` | Affiliate/sponsored configuration (currently disabled; rankings are never influenced). |

## Rate limits

Default per-IP limits: auth endpoints 20/min, chat 40/min, search 120/min, API 120/min (configurable via `RATE_LIMIT_AUTH_PER_MINUTE` and `RATE_LIMIT_API_PER_MINUTE`). Exceeding a limit returns 429 with `rate_limited`.
