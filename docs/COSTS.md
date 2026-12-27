# Estimated operating costs

> **Pricing status:** These are planning estimates, not verified vendor quotes. List prices change and depend on region, commitment and usage. Confirm current prices on each provider's pricing page before budgeting. The build machine had no cloud accounts, so no bills or invoices were observed.

PickWise is designed to run at **near-zero cost** in demo/local mode and to scale predictably when live providers, Redis, managed databases or an LLM are enabled.

## 1. Cost drivers

| Component | When it costs money | Notes |
| --- | --- | --- |
| Frontend hosting | Always in production | Static/SSR Next.js; free tiers exist for hobby projects |
| Backend compute | Always in production | Small container is enough for low traffic; provider calls are I/O-bound |
| PostgreSQL | Managed DB or VPS disk | Demo dataset is tiny (<50 MB); grows with products, reviews, price history |
| Redis | Managed Redis or VPS RAM | Cache + Celery broker; small instances suffice |
| Celery worker/beat | Extra container(s) | Optional; the in-process scheduler covers single-instance deployments |
| Product data providers | Per provider agreement | Generic feed can be your own/affiliated source; Amazon/Flipkart cost is commission-based, not API fees, under their programmes (terms vary) |
| Web search API | If you add one | Typically metered per 1,000 queries |
| LLM phrasing | Only if `AI_PROVIDER=openai` | Per-token input/output; disabled by default |
| SMTP email | Typically free at low volume | Transactional email providers have free tiers |
| Google OAuth | Free | Google Cloud OAuth itself has no fee |
| Domain / TLS | Domain registration | TLS via Let's Encrypt/Caddy or platform certificates is free |

## 2. Reference deployment scenarios (monthly estimates, USD)

Numbers are indicative ranges for a small launch (hundreds to a few thousand monthly visitors, demo or lightly used live catalogue). Check current pricing.

| Scenario | Typical stack | Estimated monthly |
| --- | --- | --- |
| **A. Local / evaluation only** | `docker compose up` on one machine or the verified SQLite path | **$0** |
| **B. Single small VPS** | 2 vCPU / 4 GB VPS running Compose (Postgres, Redis, backend, worker, beat, frontend) + Caddy TLS + domain | ~$12–$30 VPS + ~$1–$2 domain amortised |
| **C. Split managed services** | Frontend on Vercel (Hobby/Pro), backend container on a container host, managed PostgreSQL small plan, managed Redis small plan | ~$0–$40 frontend + ~$5–$25 backend compute + ~$10–$25 database + ~$0–$15 Redis |
| **D. Scenario C + LLM phrasing** | As C, with `AI_PROVIDER=openai` on a small model for a fraction of chat turns | Add ~$1–$20 depending on chat volume |

A typical usage assumption for D: 1,000 chats/month, ~700 input tokens and ~350 output tokens per LLM-phrased turn, 30% of turns sent to the LLM. At an illustrative small-model price of $0.15 per 1M input tokens and $0.60 per 1M output tokens, that is roughly **$0.05–$0.10/month** of token spend. Larger models or more traffic scale linearly — recheck the model price list before enabling.

## 3. Data and storage growth (estimates)

| Data | Growth assumption | Storage impact |
| --- | --- | --- |
| Products + offers | 1,000 live products, 3 offers each | Tens of MB with indexes |
| Price history | 1 snapshot/offer/day, 1,000 offers | ~365k rows/year; still well under 1 GB |
| Reviews | 50k texts + analysis JSON | Hundreds of MB at most |
| Search history, conversations, notifications | Per active user | Small; prune or archive if needed |
| Demo catalogue | 75 products, 120 days history, ~800 reviews | ~5–15 MB in PostgreSQL, smaller in SQLite |

Managed database plans with 1–10 GB storage are sufficient for early stages. Backups add provider-dependent snapshot storage.

## 4. Provider and API costs

- **Demo mode:** no external data calls, no LLM calls, no email (dev links shown instead). Cost is hosting only.
- **Generic feed:** no per-call fee from PickWise; your feed provider's costs/agreements apply.
- **Amazon PA-API / Flipkart Affiliate:** these programmes generally pay commission rather than charge API fees, but require approval and compliance with their terms. The adapters are stubs in this build, so no traffic is sent.
- **Web search:** not implemented. If added, licensed search APIs are usually priced per 1,000 queries (often with a free monthly allowance; check current pricing).
- **LLM:** only when `AI_PROVIDER=openai` and `AI_API_KEY` are set; priced per token by your chosen provider/model. The rule-based WiseBot is the default and costs nothing.

## 5. Cost controls built in

- Response caching (`CACHE_TTL_SECONDS`, default 600s) with Redis or in-memory cache.
- Provider timeouts (`REQUEST_TIMEOUT_SECONDS`, default 8s) and bounded concurrency (`MAX_CONCURRENT_REQUESTS`, default 6).
- Rate limits on auth, chat and API endpoints.
- LLM disabled by default with a grounding guard and fallback.
- Celery schedules are conservative (alerts every 15 min, catalogue every 6 h).
- Admin dashboard shows provider usage and failures and states that no paid provider credentials are configured (estimated API spend $0) until you enable them.

## 6. What is not included in these estimates

- Your time for setup, compliance review, content moderation and support.
- Legal review of retailer terms, privacy policy and terms of service.
- Paid monitoring/APM/logging add-ons (none bundled; free tiers may suffice).
- Paid stock imagery or product photography (demo uses local placeholder SVGs).
- Taxes and currency conversion.
