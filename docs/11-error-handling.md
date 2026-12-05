# Phase 11 — Error-Handling Review

**Objective:** check every failure the app can meet, from bad input to a dead
server, end to end: what the API returns, what gets logged, and what the user
sees. Fix whatever is unclear, unhelpful or inconsistent.

The rule from Phase 1 still applies: errors always come back as
`{"error": {"code", "message", "details"}}`, messages are safe to show to
users, and internal details (stack traces, SQL, provider responses) only go to
the server log.

---

## 1. How the review was done

Every scenario was triggered for real rather than only read in the code:

| Piece | Setup |
|---|---|
| Rate provider | A small fake Twelve Data server that can be switched between *working*, *out of credits*, *slow*, *HTTP 500*, *HTML instead of JSON* and *wrong API key*, so no real credits were spent |
| Backend | A second Django server (port 1201) using the fake provider and a throwaway SQLite database, so your real data and cache were never touched |
| Database down | Gunicorn (the production server) with a `DATABASE_URL` pointing at a port with no PostgreSQL |
| Frontend | The production build served by `vite preview`, once against the test backend and once against a port with nothing on it, captured with headless Chrome |

---

## 2. Results

### 2.1 API: status code and error code for each scenario

| Scenario | HTTP | `code` | Notes |
|---|---|---|---|
| Missing / invalid / same / unsupported currency | 400 | `validation_error` | `details` names the field |
| Invalid amount, `days` out of range | 400 | `validation_error` | |
| Malformed JSON body | 400 | `parse_error` | **Changed:** "The request body is not valid JSON." (was the Python parser's text) |
| Unknown history id, invalid page | 404 | `not_found` | |
| Unknown `/api/...` URL | 404 | `not_found` | **Fixed:** was Django's HTML debug page while `DEBUG=True` |
| Wrong HTTP method | 405 | `method_not_allowed` | |
| Provider out of credits **for the minute** | 503 | `upstream_rate_limited` | **New:** `details.retry_after` + `Retry-After` header (seconds until the minute resets) |
| Provider out of credits **for the day** | 503 | `upstream_daily_limit` | **New:** says "tomorrow" instead of "in a minute" |
| Provider slow (over `TWELVEDATA_TIMEOUT_SECONDS`) | 504 | `upstream_timeout` | |
| Provider down, unreachable, HTTP 5xx | 503 | `upstream_unavailable` | |
| Wrong API key | 503 | `upstream_unavailable` | The log says `Check TWELVEDATA_API_KEY` |
| Provider sends HTML / empty / malformed data | 502 | `upstream_bad_response` | |
| Pair the provider cannot price | 404 | `rate_not_available` | |
| Too many requests from one visitor (our own limit) | 429 | `throttled` | **Changed:** "Too many requests. Please wait 42 seconds and try again." + `details.retry_after` |
| Database down (production server) | 503 | `database_error` | `/api/health/` answers `{"status": "error", "database": "unavailable"}` |
| Bug (unexpected exception) | 500 | `server_error` | Traceback in the log only |

Nothing in any message exposed internals, and every failure was logged with
enough detail to fix it.

### 2.2 What the user sees

| Situation | Before | After |
|---|---|---|
| Provider out of credits | "…try again in a minute" with a **Try again** button that failed again if clicked right away | The button is disabled and counts down (**Wait 23 s**); the panel then **retries by itself** and fills in |
| Backend down or unreachable (dashboard) | The same message **three times**, plus empty boxes with only titles | **One** message at the top with one **Try again** that reloads everything; each panel says *Unavailable right now.* |
| No conversions in the last 4 weeks | "Conversion activity" was an empty box | An empty state: *No recent conversions* |
| History, Currencies, Converter pages | One clear message each | Unchanged (already good); the Converter also shows the countdown after a rate limit, without converting by itself |

---

## 3. Key code explained

### 3.1 Telling the browser when to retry

Twelve Data's per-minute credits reset at the start of each clock minute, so
the backend can work out the wait exactly (`apps/converter/twelvedata.py`):

```python
def seconds_until_next_minute(now=None) -> int:
    now = now or datetime.now(UTC)
    return 61 - now.second  # one extra second allows for clock drift
```

The error carries it in `details`, and the exception handler
(`common/exceptions.py`) also sets the standard `Retry-After` header for any
error that has a `retry_after`. The body copy matters: in production the
browser calls the API from another origin (Vercel → Render), and JavaScript
can only read custom headers that CORS explicitly exposes. A field in the JSON
body always works.

Twelve Data uses the same HTTP 429 for both limits; only the message differs.
The client checks for "day" so it never promises "a minute" when the daily
800 are gone.

### 3.2 Counting down and retrying in the browser

`ApiError` (`services/api.js`) turns `details.retry_after` into `retryAt`, the
moment a new attempt can succeed. `ErrorMessage` (`components/Feedback.jsx`)
then:

- shows *Retrying automatically in 23 s.* and disables the button,
- calls `onRetry` once when the time is up (only where a retry button is
  offered; the Converter never re-submits a conversion on its own),
- hides the ticking number from screen readers, because `role="alert"` would
  announce every second; they hear one fixed sentence instead.

### 3.3 One message when the whole server is down

`isServerDown(error)` (`services/api.js`) recognises the errors that mean the
server itself cannot answer: `network_error`, `http_error` (a non-JSON reply
such as a proxy's 502 page) and `database_error`. The dashboard shows the
first such error once, above all panels, and passes `serverDown` to
`RateTrend` so it shows a quiet note instead of its own copy of the message.
Its **Try again** reloads the market data, statistics, currency list and chart
together.

### 3.4 JSON 404s in development

Django's `handler404` only runs when `DEBUG=False`. A catch-all at the end of
`config/urls.py` makes unknown `/api/...` URLs return JSON in development too:

```python
re_path(r"^api/", json_page_not_found),  # must stay last
```

---

## 4. Terminal commands

```bash
python3 manage.py test     # from the project folder: 104 backend tests
cd frontend && npm run lint
```

New tests cover: JSON 404 with `DEBUG=True`, the throttle and parse-error
messages, the `Retry-After` header, per-minute vs daily provider limits and the
`seconds_until_next_minute` arithmetic.

---

## 5. Checking it yourself

| To see | Do this |
|---|---|
| The "server down" banner | Stop the backend (Ctrl+C in its terminal) and reload the dashboard. Start it again and click **Try again** |
| The rate-limit countdown | Right after starting the backend, switch the chart quickly between 7D, 1M, 3M and 1Y and a few pairs (each new one costs a credit; the first dashboard load already used 8) |
| A JSON 404 | Open http://localhost:5173/api/nope/ |
| The wrong-key message | Change one character of `TWELVEDATA_API_KEY` in `.env`, restart the backend, look up a new pair, then read the backend terminal. Change it back afterwards |

---

## 6. Common errors and solutions

| Symptom | Cause | Fix |
|---|---|---|
| `runserver` stops at once with a long traceback ending in `connection failed: … port 5432` | PostgreSQL is not running (the development server checks the database at startup) | Start PostgreSQL, then run the server again |
| "…request limit has been reached" with a countdown | The free plan's 8 credits a minute are used up | Nothing: it retries by itself. Cached data costs nothing, so it is rare after the first minute |
| "…daily request limit has been reached" | 800 credits used today | Wait until tomorrow, or set `FX_PROVIDER=frankfurter` in `.env` and restart |
| "The exchange-rate provider is unavailable" and the log says `Check TWELVEDATA_API_KEY` | Wrong or expired key | Copy the key again from https://twelvedata.com/account/api-keys into `.env` |
| "The FXConvert server is not responding" | The backend is not running, or the frontend proxies to the wrong port | Start it with `python3 manage.py runserver 1200`; check `VITE_API_PROXY_TARGET` in `frontend/.env.local` |

---

## 7. Completion checklist

- [x] Every scenario in the Phase 1 error plan triggered end to end, plus the new provider ones
- [x] Unknown API URLs return JSON in development as well as production
- [x] Rate limits say how long to wait (body and `Retry-After` header); daily limit reported separately
- [x] Plain wording for throttling and malformed JSON
- [x] Frontend counts down and retries rate-limited panels by itself
- [x] Dashboard shows one message when the server is down, and quiet notes in the panels
- [x] Empty state for conversion activity
- [x] 104 backend tests pass; frontend lint and build pass
