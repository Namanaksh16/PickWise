# Integration setup guide

This document lists every external integration, whether it is implemented in this codebase, what credentials it needs, and what to do to enable it. PickWise never invents third-party API endpoints; unconfigured providers are reported as `not_configured` in search results and the admin dashboard.

## Summary

| Integration | Status in this repo | Required credentials | Approval needed? |
| --- | --- | --- | --- |
| Demo catalogue (synthetic) | Implemented, active in demo/hybrid modes | None | No |
| Generic product feed (`PRODUCT_FEED_URL`) | Implemented | URL; optional bearer token | No — you must be authorised to use the feed |
| Amazon Product Advertising API | **Stub only** (`not_configured`) | PA-API access key, secret, partner tag, region | Yes — Amazon Associates approval |
| Flipkart Affiliate API | **Stub only** (`not_configured`) | Affiliate ID + token from Flipkart | Yes — Flipkart Affiliate approval |
| Authorised web search API | **Stub only** (`not_configured`) | Provider API key | Depends on provider |
| Google OAuth sign-in | Implemented, disabled without credentials | Google OAuth client ID + secret | Google Cloud project |
| OpenAI-compatible LLM phrasing | Implemented, disabled by default | API key, base URL, model | No |
| SMTP email | Implemented, disabled without credentials | Host, port, username, password, from address | No |
| Redis cache + Celery | Implemented, optional | `REDIS_URL` | No |
| Sentry/APM | Not implemented | — | — |

---

## 1. Generic product feed (implemented)

The only live retail adapter in this version. Point `PRODUCT_FEED_URL` at an HTTPS JSON endpoint you are permitted to use.

```
GET <PRODUCT_FEED_URL>
Authorization: Bearer <PRODUCT_FEED_API_KEY>   # only sent when the key is set
Accept: application/json
```

Expected response shape (extra fields are ignored):

```json
{
  "products": [
    {
      "source_id": "sku-123",
      "title": "Example Wireless Earbuds 45H",
      "brand": "Example",
      "category": "earbuds",
      "model_number": "EX-45",
      "gtin": "8900000000000",
      "url": "https://shop.example.com/earbuds-45",
      "image_url": "https://shop.example.com/img/earbuds-45.jpg",
      "retailer": "Example Store",
      "seller_name": "Example Retail",
      "price": 1499,
      "mrp": 2999,
      "currency": "INR",
      "shipping_cost": 0,
      "in_stock": true,
      "delivery_estimate": "2-4 days",
      "warranty": "1 year",
      "return_policy": "7 days",
      "rating": 4.3,
      "rating_count": 1250,
      "features": ["ENC mic", "45H playtime"],
      "specs": { "battery life": "45 hours", "bluetooth": "5.3" },
      "reviews": [
        { "external_id": "r1", "rating": 4, "title": "Good", "text": "...", "review_date": "2026-01-10", "verified_purchase": true }
      ]
    }
  ]
}
```

Notes:
- Use `DATA_MODE=live` (feed only) or `hybrid` (feed + demo catalogue). In `live`, synthetic products are never shown.
- Listings are normalised and matched against existing products (GTIN/model first, then brand + title similarity, variant-aware). Duplicate offers merge into one product; ambiguous matches go to **Admin → Review queue** for merge/reject.
- Offer URLs are opened as provided (marked `nofollow sponsored`); affiliate tag injection is **not** implemented.
- Provider errors are isolated: a timeout or non-200 response is logged in `provider_requests` and the search continues with other providers.
- Test a feed manually: `curl -H "Authorization: Bearer $PRODUCT_FEED_API_KEY" "$PRODUCT_FEED_URL" | head -c 500`, then run an admin catalogue refresh (**Admin → Jobs → Refresh catalogue**) or search.

## 2. Amazon Product Advertising API (stub)

- **Status:** adapter exists only to report `not_configured`. No endpoint is called and no signature is generated.
- **Why:** PA-API requires an approved Amazon Associates account (with qualifying sales) plus access keys, a partner tag and a region host. The API version and endpoint depend on your approval and region, so hard-coding assumptions would be misleading.
- **Enable:** set `AMAZON_PROVIDER_ENABLED=true` **only after** implementing a real adapter in `backend/app/providers/retailer_stubs.py` (or a new module) that uses your approved credentials, respects PA-API rate limits and caches responses.
- Amazon's terms restrict how prices and data may be stored and displayed. Review the current operating agreement before implementing.

## 3. Flipkart Affiliate API (stub)

- **Status:** same as Amazon — `not_configured` stub.
- **Why:** Flipkart's affiliate/product API requires approval and issues an affiliate ID and token via its affiliate dashboard. Endpoints and required headers change; they were not verified for this build.
- **Enable:** obtain approval, then implement a real adapter similar to the generic feed and set `FLIPKART_PROVIDER_ENABLED=true`.

## 4. Authorised web search (stub)

- `SEARCH_PROVIDER` / `SEARCH_API_KEY` are placeholders for a licensed search API (e.g. Brave Search, Bing Web Search, Tavily). The web research provider reports `not_configured` and makes no requests.
- If you add one, use it only to discover product pages you are allowed to read, respect robots.txt and terms, and do not scrape retailers that prohibit it.
- PickWise does not scrape Amazon, Flipkart or other retailers in this version.

## 5. Google OAuth sign-in (implemented, optional)

1. In Google Cloud Console create an OAuth 2.0 Client ID of type **Web application**.
2. Add an authorised redirect URI: `<BACKEND_URL>/api/v1/auth/google/callback` (for example `https://api.yourdomain.com/api/v1/auth/google/callback`; locally `http://localhost:8000/api/v1/auth/google/callback`).
3. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`.
4. Restart the backend. `/api/v1/meta` then reports `features.google_oauth: true`, and the login page enables **Continue with Google**.
5. The callback validates a short-lived `pw_oauth_state` cookie, exchanges the code for an ID token, verifies the email, and links to an existing account with the same verified email or creates a new one.

Without the variables the button is disabled with an explanation, and `GET /api/v1/auth/google` returns 503 `not_configured`.

## 6. LLM phrasing layer (implemented, optional)

- `AI_PROVIDER=none` (default) uses the built-in rule-based WiseBot: no external calls, no cost.
- `AI_PROVIDER=openai` with `AI_API_KEY` (and optional `AI_BASE_URL`, `AI_MODEL`) sends a prompt containing the already-computed, grounded reply and data to an OpenAI-compatible `/chat/completions` endpoint for phrasing only.
- A grounding guard checks that every number in the LLM output appears in the source data; if not, the deterministic reply is returned instead. `ai_used: true` is reported in chat responses when LLM output was accepted.
- If the LLM call fails or times out, WiseBot falls back to the rule-based reply.
- `EMBEDDING_MODEL` is reserved for future semantic search; no embeddings are generated now.

## 7. SMTP email (implemented, optional)

Set `SMTP_HOST`, `SMTP_PORT` (587 default, STARTTLS), `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`. Emails sent: email verification, password reset, price alert notifications (when the user has email alert notifications enabled).

Without SMTP in non-production, the API returns `dev_verification_url` / `dev_reset_url` and the UI shows the link directly. In production (`APP_ENV=production`) these fields are not returned; unverified users can still use accounts but cannot receive reset/verification emails until SMTP is configured.

## 8. Redis and Celery (implemented, optional)

- Set `REDIS_URL=redis://localhost:6379/0` (or TLS URL) to enable the Redis response cache and Celery.
- Start worker and beat:
  ```bash
  celery -A app.workers.celery_app.celery_app worker --loglevel=info
  celery -A app.workers.celery_app.celery_app beat --loglevel=info
  ```
- Schedules: price-alert check every 15 minutes, catalogue refresh every 6 hours, session cleanup daily at 03:30 UTC.
- Without Redis, an in-process scheduler in the API process checks price alerts every `WORKER_INTERVAL_SECONDS` (default 1800) and the cache is in-memory.

## Credential checklist

| Variable | Required for | Optional? |
| --- | --- | --- |
| `DATABASE_URL` | Persistence | Required in production (SQLite default for local development) |
| `SESSION_SECRET` | Session/token signing | Required in production; dev default is insecure |
| `REDIS_URL` | Redis cache, Celery | Optional |
| `PRODUCT_FEED_URL`, `PRODUCT_FEED_API_KEY` | Live product data | Optional; required for any live catalogue without writing your own adapter |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google sign-in | Optional |
| `AI_PROVIDER`, `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL` | LLM phrasing | Optional |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | Outbound email | Optional |
| `SEARCH_PROVIDER`, `SEARCH_API_KEY` | Web research | Optional placeholder; not implemented |
| `AMAZON_PROVIDER_ENABLED`, `FLIPKART_PROVIDER_ENABLED` | Retailer APIs | Optional flags; adapters are stubs requiring approval and implementation |
| `EMBEDDING_MODEL` | Future semantic search | Optional; unused |
