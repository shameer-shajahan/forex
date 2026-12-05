# Phase 1 — Planning and Architecture

**Objective:** decide *what* we build and *how the pieces fit* before writing
code, so every later phase has a clear target. Each decision below records the
reason for it, so you can defend it in an interview.

---

## 1. Facts about the Frankfurter API (verified 2026-12-05)

These were checked against the live API, not assumed. The design depends on them.

| Request | Result |
|---|---|
| `GET https://api.frankfurter.dev/v2/currencies` | JSON **list** of 200 objects: `{"iso_code", "iso_numeric", "name", "symbol", "type", "start_date", "end_date"}` |
| ↳ `type` values | `currency` (161 fiat currencies), `crypto` (35), `metal` (4) |
| `GET /v2/rate/USD/AED` | `{"date": "2026-12-06", "base": "USD", "quote": "AED", "rate": 3.6725}` |
| `GET /v2/rate/USD/XXX` (invalid) | **HTTP 422** `{"status": 422, "message": "invalid currency: XXX"}` |
| `GET /v2/nope` | **HTTP 404** `{"status": 404, "message": "not found"}` |
| `GET /v2/rates?base=USD&quotes=AED,EUR` | JSON list of rate objects (several quotes in one call) |

Things that affect the code:

1. **`rate` is a JSON number.** Sometimes it is a float (`3.6725`) and sometimes an
   int (`12057`). A plain `response.json()` turns floats into Python `float`,
   which cannot hold `3.6725` exactly. We parse with
   `json.loads(text, parse_float=Decimal)` so rates go **straight from text to
   `Decimal`** and never become a float.
2. **Rate dates differ per currency.** USD→AED was dated 2026-12-06 while
   USD→BTC was dated 2026-12-04. We store and display the date the API returns
   for *that* pair, never "today".
3. **Rates span about 13 orders of magnitude** among fiat currencies:
   IRR→KWD = `0.00000015763` (11 decimal places), KWD→IRR = `6344001`. Our
   database columns must hold both (see §5).
4. **Codes are case-insensitive** upstream (`usd` works), but we normalise to
   upper case ourselves.

> **Important disclaimer (shown in the UI):** Frankfurter publishes *reference*
> rates from central banks and other public sources, typically updated once per
> working day. They are **not** live broker bid/ask quotes and must not be
> presented as tradable prices.

---

## 2. Scope decisions

| Decision | Reason |
|---|---|
| **Fiat currencies only** (161 of the 200 assets) | This is a *Forex* converter. Crypto and metals need different precision rules (8+ decimals), so including them would complicate money handling for little benefit. The filter is one line in the sync service if you want to add them later. |
| **No user accounts** | The brief has no login requirement. The API is public; abuse is limited with **rate limiting** (DRF throttling) on the endpoints that call Frankfurter. Conversion history is shared by everyone, which is fine for a demo. A real product would add authentication and per-user history. |
| **PostgreSQL from day one** (not only at Phase 13) | SQLite has no real `DECIMAL` column type. Developing on the same database as production avoids "works on my machine" surprises with money values. |
| **Same-currency conversion rejected** (USD→USD) | It is almost always a user mistake, and the result is trivially 1:1. |
| **Converted amount rounded to 2 decimal places** | Most fiat currencies have 2 minor units (cents). Simplification: JPY has 0 and KWD/BHD have 3; a production system would use the ISO 4217 minor-unit table. The **rate** keeps full precision. |

---

## 3. Architecture

```
┌────────────────────┐   HTTPS + JSON    ┌──────────────────────────────────────────┐   HTTPS   ┌──────────────────┐
│ React (Vite)       │ ────────────────▶ │ Django + Django REST Framework           │ ────────▶ │ Frankfurter API  │
│                    │ ◀──────────────── │                                          │ ◀──────── │ (reference rates)│
│ pages/  components/│                   │  urls.py → views.py → serializers.py     │           └──────────────────┘
│ services/api.js    │                   │                 │  (HTTP layer: parse,   │
│ (axios, one place  │                   │                 ▼   validate, respond)   │
│  for all API calls)│                   │  services.py  (business logic: talk to   │
└────────────────────┘                   │                 Frankfurter, cache rates,│
                                         │                 Decimal maths)           │
                                         │                 │  Django ORM            │
                                         └─────────────────┼────────────────────────┘
                                                           ▼
                                               ┌───────────────────────┐
                                               │ PostgreSQL            │
                                               │  Currency             │
                                               │  ExchangeRateCache    │
                                               │  ConversionHistory    │
                                               └───────────────────────┘
```

### Responsibilities: who does what

| Layer | Knows about | Must NOT do |
|---|---|---|
| **React** | Screens, user input, displaying results and errors | Calculate money, or call Frankfurter directly |
| **views.py** | HTTP: read the request, pick the serializer, call a service, return a status code | Contain business rules or `requests.get(...)` calls |
| **serializers.py** | Validate input (amount > 0, valid codes…), shape output JSON | Call external APIs |
| **services.py** | Business logic: fetch/cache rates, Decimal maths, save history in a transaction | Know about HTTP requests/responses |
| **models.py** | Table structure, constraints, field validation | Call external APIs |

**Why a separate service layer?** The same "get a rate" logic is needed by the
`/api/rates/` view, the `/api/convert/` view and a management command. Keeping
it out of the views means it can be reused, and it can be tested by mocking
**one** HTTP call, without going through Django's request/response cycle.

---

## 4. Data flow: what happens when the user clicks "Convert"

```
 1. React        POST /api/convert/  {"from_currency":"usd","to_currency":"AED","amount":"100"}
 2. Django       URL router → ConvertView
 3. Serializer   upper-cases codes; checks both exist in the Currency table and differ;
                 amount is a Decimal > 0, ≤ 1,000,000,000, ≤ 2 decimal places
                 (invalid → 400 validation_error, nothing else happens)
 4. Service      get_rate("USD","AED"):
                   a. ExchangeRateCache row for USD→AED fetched < 1 hour ago? → use it
                   b. otherwise GET https://api.frankfurter.dev/v2/rate/USD/AED
                      (timeout, error handling, JSON parsed straight to Decimal)
                      → upsert the cache row
 5. Service      converted = (amount × rate) rounded to 0.01 (ROUND_HALF_UP)
 6. Service      INSERT ConversionHistory (inside transaction.atomic)
 7. Serializer   Decimal → JSON strings: "3.6725", "367.25"
 8. Django       201 Created
 9. React        shows 367.25 AED, rate 1 USD = 3.6725 AED, rate date 2026-12-06
```

---

## 5. Database design

### Money rules (apply everywhere)

1. **`Decimal` only.** Never `float` for money: `0.1 + 0.2 == 0.30000000000000004` in floating point.
2. **Parse API rates directly to `Decimal`** (`parse_float=Decimal`); never `Decimal(some_float)`.
3. **Calculate with the exact rate you store and display**, so anyone can
   check `amount × exchange_rate = converted_amount` from the history table.
4. **Round once, at the end**, with an explicit rule (`ROUND_HALF_UP`), using a
   high-precision `decimal.localcontext()` for the multiplication.
5. **API sends decimals as strings** (`"367.25"`), because JavaScript numbers
   are floats too.

### `Currency`: supported currencies (synced from Frankfurter)

| Field | Type | Notes |
|---|---|---|
| id | BigAutoField | |
| currency_code | CharField(3), **unique** | ISO 4217, e.g. `USD`; validated `^[A-Z]{3}$` |
| currency_name | CharField(100) | `United States Dollar` |
| symbol | CharField(10), blank | `$`: useful for the UI (addition to the brief) |
| is_active | Boolean, default True | Admin can hide a currency; set False if upstream drops it |
| created_at / updated_at | DateTime | `auto_now_add` / `auto_now` |

### `ExchangeRateCache`: last fetched rate per pair

| Field | Type | Notes |
|---|---|---|
| base_currency / target_currency | CharField(3) | **unique together** (one row per pair) |
| exchange_rate | Decimal(28, 16) | 16 decimal places holds IRR→KWD (`0.00000015763`) with room to spare; 12 integer digits holds KWD→IRR (`6344001`) |
| rate_date | Date | Date the *provider* says the rate is for |
| fetched_at | DateTime, indexed | When *we* fetched it; used for cache expiry and the dashboard's "latest rates" |

### `ConversionHistory`: one row per conversion (an immutable record)

| Field | Type | Notes |
|---|---|---|
| from_currency / to_currency | CharField(3) | Stored as **text, not foreign keys**: a history row is a snapshot of what happened and must stay valid even if the Currency table changes |
| amount | Decimal(14, 2) | Validation caps it at 1,000,000,000 |
| exchange_rate | Decimal(28, 16) | The exact rate used |
| converted_amount | Decimal(24, 2) | Max ≈ 1e9 × 6.3e6 ≈ 6.3e15 → 16 integer digits; 22 allowed |
| rate_date | Date | |
| created_at | DateTime, indexed | |

**Database constraints** (enforced by PostgreSQL even if application code has a bug):
`amount > 0`, `exchange_rate > 0`, `converted_amount >= 0`,
`from_currency <> to_currency`, unique `(base_currency, target_currency)` in the cache.

**Indexes:** `created_at` (history list newest first, recent activity),
`(from_currency, to_currency, created_at)` (filter history by pair), `fetched_at`
on the cache (latest rates).

---

## 6. Caching strategy

| Data | Where cached | Lifetime | Why |
|---|---|---|---|
| Currency list | `Currency` table | Re-synced when the table is empty or older than 24 h; also `python manage.py sync_currencies` | Changes very rarely; validation needs it on every request |
| Exchange rates | `ExchangeRateCache` table | 1 hour (`FX_RATE_CACHE_TTL_SECONDS`) | Frankfurter updates about once per working day; an hour keeps data fresh while cutting upstream calls |

**Why cache in a database table rather than in memory?** An in-memory cache is
lost on every restart (Render's free tier sleeps and restarts often) and is not
shared between Gunicorn worker processes. A table survives restarts, is shared
by all workers, needs no Redis, and also feeds the dashboard's "latest rates"
panel.

---

## 7. API contract

Base URL: `/api/`. All bodies are JSON. Decimals are strings.

| Method | Path | Purpose | Success |
|---|---|---|---|
| GET | `/api/health/` | App + database status | 200 |
| GET | `/api/currencies/` | Active currencies (not paginated, ~161 rows for dropdowns) | 200 |
| GET | `/api/rates/?from=USD&to=AED` | Current rate for a pair | 200 |
| POST | `/api/convert/` | Convert and save to history | **201** (a history record is created) |
| GET | `/api/history/?page=1&page_size=10&from_currency=USD&to_currency=AED` | Paginated history, optional pair filter | 200 |
| GET / DELETE | `/api/history/{id}/` | One record / delete it | 200 / 204 |
| GET | `/api/dashboard/` | Totals, top currencies & pairs, recent activity, latest rates | 200 |

### Standard error format (implemented in Phase 2)

```json
{
  "error": {
    "code": "validation_error",
    "message": "Ensure this value is greater than 0.",
    "details": { "amount": ["Ensure this value is greater than 0."] }
  }
}
```

### Error handling plan

| Scenario | Detected in | HTTP | `code` |
|---|---|---|---|
| Invalid / unsupported currency code | serializer | 400 | `validation_error` |
| Same source and target currency | serializer | 400 | `validation_error` |
| Invalid amount (≤ 0, not a number, too large, > 2 decimals) | serializer | 400 | `validation_error` |
| Rate provider timeout | service | 504 | `upstream_timeout` |
| Rate provider down / connection error / HTTP 5xx / wrong API key | service | 503 | `upstream_unavailable` |
| Provider credits used up for the minute (Phase 11) | service | 503 | `upstream_rate_limited` (+ `retry_after`) |
| Provider credits used up for the day (Phase 11) | service | 503 | `upstream_daily_limit` |
| Rate provider has no rate for the pair | service | 404 | `rate_not_available` |
| Empty or malformed provider response | service | 502 | `upstream_bad_response` |
| Database error | exception handler | 503 | `database_error` |
| Too many requests | DRF throttling | 429 | `throttled` (+ `retry_after`) |
| Unknown URL | Django handler404 + `/api/` catch-all | 404 | `not_found` |
| Bug (unexpected exception) | exception handler | 500 | `server_error` (details only in server log) |
| Browser cannot reach the backend | React (axios) | n/a | Friendly "cannot reach server" message |

---

## 8. Security approach

- Secrets and environment-specific values come from environment variables (`.env` locally, git-ignored).
- `DEBUG` defaults to **False**; the app refuses to start without `DJANGO_SECRET_KEY`.
- Production: HTTPS redirect, HSTS, secure cookies, JSON-only API (no browsable API).
- CORS: only the React app's origin may call `/api/`.
- Throttling on endpoints that call Frankfurter, so the site cannot be used to flood the provider.
- Errors never expose stack traces, SQL or upstream responses; those go to the server log.
- Dedicated least-privilege PostgreSQL role (`fxconvert`), not the superuser.

---

## 9. Target folder structure

```
forex/                         ← repository root ("FXConvert")
├── README.md
├── .gitignore
├── docs/                      ← one guide per phase
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env.example           ← documented template (committed)
│   ├── .env                   ← real local values (git-ignored)
│   ├── config/                ← project settings, root URLs, WSGI/ASGI
│   ├── common/                ← shared: error handling, health check, pagination
│   └── apps/
│       ├── converter/         ← models, services (Frankfurter), serializers, views, tests
│       │   └── management/commands/sync_currencies.py
│       └── dashboard/         ← statistics view (no models of its own)
└── frontend/                  ← React + Vite (Phase 7)
    └── src/{components,pages,services,hooks,utils}
```

---

## 10. Roadmap

| Phase | Deliverable | Status |
|---|---|---|
| 1 | Architecture plan (this document) | ✅ |
| 2 | Django project, settings, PostgreSQL, error format, health check | ✅ |
| 3 | Models, constraints, migrations, admin | ✅ |
| 4 | Frankfurter service layer + caching + `sync_currencies` command | ✅ |
| 5 | REST endpoints (currencies, rates, convert, history) + throttling | ✅ |
| 6 | Postman collection and manual API testing | manual testing ✅, collection pending |
| 7–9 | React app: layout, pages, components, API connection | ✅ |
| 10 | History filters/pagination + dashboard statistics | ✅ |
| 11 | Error handling pass (backend and frontend) | ✅ [docs/11](11-error-handling.md) |
| 12 | Backend and frontend test suites | |
| 13 | PostgreSQL production configuration (Neon) | ✅ [docs/13](13-neon-postgresql.md) |
| 14 | Git and GitHub | ✅ |
| 15 | Deploy: Render (API) + Vercel (React) | ✅ [docs/15](15-deployment.md) |

---

## Completion checklist

- [x] Inspected the empty workspace and local toolchain (Python 3.13, Node 24, PostgreSQL 17)
- [x] Verified real Frankfurter v2 response shapes, error codes and rate ranges
- [x] Decided scope, layers, data model, precision, caching, API contract and error codes
- [x] Recorded the reason for every non-obvious decision
