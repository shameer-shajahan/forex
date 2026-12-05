# Phases 7–10 — React Frontend and Forex Dashboard

**Objective:** a React (Vite) app that uses the Phase 3–5 API:

- **Dashboard:** major-pair quotes, a rate-trend chart, conversion activity and the currency mix.
- **Converter**, **History** (filter, pagination, delete) and **Currencies** (search and rate lookup).

The visual design follows the [codexrui dashboard-v62](https://codexrui.com/components/dashboard-v62)
reference you chose: a warm neutral canvas, rounded cards, a black pill for the
active item, sage-green accents and a few slightly tilted cards. Every number on
screen comes from the backend. The frontend never invents or calculates a rate.

---

## 1. Files created

| File | Purpose |
|---|---|
| `frontend/package.json` | React 19, react-router-dom, axios, lucide-react, DM Sans font; oxlint for linting |
| `frontend/vite.config.js` | Dev server; forwards `/api` to Django (no CORS needed in development) |
| `frontend/.env.example` | Documents `VITE_API_PROXY_TARGET` (dev) and `VITE_API_BASE_URL` (production) |
| `frontend/.env.local` | Your local override: proxy to port 8001 (**git-ignored**) |
| `src/main.jsx`, `src/App.jsx` | Entry point, router, app shell (icon rail + page) |
| `src/services/api.js` | **The only place that makes HTTP calls**; turns every failure into an `ApiError` |
| `src/hooks/useApi.js` | Load data, with loading/error state, retry and request cancelling |
| `src/hooks/useCurrencies.js` | Currency list, fetched once and shared by every page |
| `src/hooks/useElementWidth.js` | Lets charts fill whatever width their card has |
| `src/utils/format.js` | Number/date formatting and the pip split for FX quotes |
| `src/utils/validation.js` | Client-side amount and pair checks (same rules as the backend) |
| `src/pages/` | `Dashboard`, `Converter`, `History`, `Currencies` |
| `src/components/` | 18 components: KPI cards, major-pairs list, charts, forms, tables, feedback |
| `src/App.css` | Design tokens and all styles (no CSS framework) |
| `public/favicon.svg` | The FXConvert mark |

---

## 2. Key code explained

### 2.1 Development without CORS: the Vite proxy

```js
// vite.config.js
server: {
  proxy: {
    '/api': { target: env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000', changeOrigin: true },
  },
},
```

The browser only talks to `http://127.0.0.1:5173`. Vite forwards `/api/...` to
Django, so in development every request is same-origin and CORS never comes up.
In production the React app is on Vercel and the API is on Render (two
origins), so `VITE_API_BASE_URL` points at the API and Django's
`CORS_ALLOWED_ORIGINS` must list the Vercel URL (Phase 15).

`.env.local` sets the target to port 8001, because port 8000 is used by another
program on this machine.

### 2.2 One API module, one error type (`services/api.js`)

```js
function toApiError(error) {
  if (axios.isCancel(error)) return error
  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT')
    return new ApiError({ code: 'timeout', message: 'The server took too long to respond. ...' })
  if (!error.response)
    return new ApiError({ code: 'network_error', message: 'Cannot reach the FXConvert server. ...' })
  const body = error.response.data?.error          // {"error": {code, message, details}}
  if (body?.message) return new ApiError({ status, code: body.code, message: body.message, details: body.details })
  return new ApiError({ status, code: 'http_error', message: status >= 500 ? '...not responding...' : '...' })
}
```

Components never import axios. Whatever went wrong (offline, timeout, a
validation error, Frankfurter down), they receive an `ApiError` whose `message`
can be shown as-is. The backend already writes user-safe messages. For anything
without our error envelope (for example an HTML 502 from a proxy), the frontend
shows a generic message instead of raw server text.

### 2.3 Loading data: `useApi`

```js
const majors = useApi((config) => api.getMajorPairs(config), [])
// -> { data, error, loading, reload }
```

- **Cancels stale requests.** Each request gets an `AbortController`. Change the
  chart pair quickly and only the latest response is used; the older ones are
  aborted, not left to arrive late and overwrite newer data.
- **Keeps old data while refreshing.** Switching from 1M to 3M keeps the current
  chart on screen (slightly faded) until the new data arrives, instead of
  flashing a spinner.
- **`reload()`** powers every "Try again" button.
- `loading` is *derived* (is the stored result for the current request?)
  rather than set inside the effect. React 19's lint rules flag `setState`
  calls made directly in an effect body.

### 2.4 Money in the browser: format, never calculate

The API sends decimals as strings (`"544.89"`). The frontend only *formats*
them with `Intl.NumberFormat`. It never adds, multiplies or rounds money,
because JavaScript numbers are floats. Every amount on screen is the exact value
the backend stored.

Dates such as `"2026-12-05"` are parsed as **local** dates. `new Date("2026-12-05")`
would mean midnight UTC, which shows as Dec 4 in the Americas.

### 2.5 Forex conventions on the dashboard

- **Pip quotes.** Traders read the last two significant digits of a quote, the
  *pips*. `splitQuote()` splits `1.0823` into a big figure `1.08` and pips `23`,
  and the KPI cards make the pips large. JPY pairs quote pips at the 2nd decimal
  place (`160.85`), others at the 4th.
- **Majors.** The seven most traded pairs, each with its latest rate, the
  change since the previous publication (a pill with an icon and sign, so the
  direction is never shown by colour alone) and a 14-day sparkline.
  Click a pair to load it into the trend chart.
- **Rate trend.** 7D / 1M / 3M / 1Y periods, any base/quote pair, and latest,
  change, high and low figures. The chart has a crosshair tooltip, arrow-key
  navigation and a "Show data table" toggle with the same numbers as a table.
- **Conversion activity.** Conversions per weekday over the last 4 weeks. The
  busiest day is dark and hatched (a second cue besides colour).
- **Currency mix.** A donut of which currencies appear in conversions: the top
  four plus "Other", with a legend that lists percentages and counts.

The chart colours were checked with a palette validator for colour-blind
separation and contrast. All text colours meet WCAG AA contrast (4.5:1).

### 2.6 The design, adapted from the reference

| Reference idea | How FXConvert uses it |
|---|---|
| Warm grey frame around a rounded canvas | `--frame #dfded9` around a `--canvas #efeee9` panel, 32px radius |
| Icon rail with a black pill on the active item | `Sidebar.jsx`. On phones it becomes a bottom tab bar |
| Pastel icon badges on KPI cards | Sage / lavender / sand badges with the currency symbol (€ £ ¥) |
| Hatched highlight bar | The busiest weekday in the activity chart |
| Slightly tilted cards | `.tilt-left` / `.tilt-right` (±0.8°), only on wide screens |
| Round search pill in the header | Searches currencies (`/currencies?q=...`) |
| Dark highlight panel | The converter result card (deep green) |

Layout breakpoints: card rows are two columns above 1180px and stack below.
Below 900px the rail becomes a bottom bar and the KPI cards stack too. Below
640px the sparklines in the major-pairs list are hidden, so rate and change
still fit. With `prefers-reduced-motion`, the chart and donut transitions are
turned off and the spinner slows down. Keyboard focus is always visible (`:focus-visible`).

### 2.7 Forms mirror the backend rules

`validation.js` checks the amount (0.01 – 1,000,000,000, at most 2 decimal
places) and the pair (two different currencies) before sending, so most
mistakes are caught instantly. The backend still validates everything. If it
returns `validation_error` with `details.amount`, the converter shows that
message under the amount field.

---

## 3. Terminal commands

```bash
# Terminal 1: the API
cd backend && source .venv/bin/activate
python manage.py runserver 127.0.0.1:8001

# Terminal 2: the React app
cd frontend
npm install
cp .env.example .env.local      # then set VITE_API_PROXY_TARGET=http://127.0.0.1:8001
npm run dev                      # http://127.0.0.1:5173

npm run lint                     # oxlint: must report no problems
npm run build                    # production bundle in dist/
```

---

## 4. Testing in the browser

| Try this | Expected |
|---|---|
| Open `/` | Greeting, 3 KPI cards (EUR/USD, GBP/USD, USD/JPY), trend chart, major pairs, activity, currency mix, recent conversions, latest rates |
| Click GBP/USD in *Major pairs* | The trend chart switches to GBP/USD; the GBP/USD card's chart button turns black |
| Hover the trend chart, or focus it and press ← → | Crosshair and tooltip move day by day |
| *Show data table* under the chart | The same points as a table |
| Converter: `1000` USD → EUR, *Convert* | Dark green result card with the converted amount, rate, inverse rate and rate date |
| Converter: amount `10.123` or `0` | An error under the amount field; nothing is sent |
| Converter: choose the same currency twice | "Choose two different currencies" |
| History: filter *From* = USD | Only USD conversions; pagination resets to page 1 |
| History: delete the last row on a page | Confirm inline; the page steps back if it is now empty |
| Header search: type `yen`, press Enter | Currencies page filtered to the yen |
| Stop the Django server, reload | "The FXConvert server is not responding. Try again in a moment." with a *Try again* button |
| Narrow the window below 900px | The rail turns into a bottom tab bar; cards stack |

---

## 5. Expected output (from this machine)

```
$ npm run lint
(no output: 0 warnings, 0 errors, exit code 0)

$ npm run build
dist/index.html                    0.66 kB │ gzip:   0.39 kB
dist/assets/index-*.css           19.24 kB │ gzip:   4.88 kB
dist/assets/index-*.js           366.21 kB │ gzip: 118.42 kB
✓ built in 376ms
```

Screenshots at desktop width (1440px) and phone width (390px) were checked for
all four pages: no overflow, no overlapping labels, and the tab bar on phones.

---

## 6. Common errors and solutions

| Symptom | Cause | Fix |
|---|---|---|
| Every card says "The FXConvert server is not responding" and the Vite terminal shows `http proxy error: /api/... ECONNREFUSED` | Django isn't running, or the proxy points at the wrong port (Vite answers 502) | Start runserver; check `VITE_API_PROXY_TARGET` in `.env.local`, then restart `npm run dev` (env files are only read at start-up) |
| "Cannot reach the FXConvert server" | No response at all: the dev server is stopped, or (in production) the API URL is wrong or the request was blocked by CORS | Check `VITE_API_BASE_URL` and Django's `CORS_ALLOWED_ORIGINS` |
| CORS error in the browser console | `VITE_API_BASE_URL` is set in development, so requests skip the proxy | Remove it locally; in production add the frontend URL to `CORS_ALLOWED_ORIGINS` |
| `Port 5173 is already in use` | Another Vite server is running | Stop it, or run `npm run dev -- --port 5174` |
| Dates one day off | Parsing `"YYYY-MM-DD"` with `new Date()` | Use `parseDate()` from `utils/format.js` |
| Dashboard shows "Market data is unavailable" but the rest works | Frankfurter is down or slow | Expected: statistics come from your database and keep working. Use *Try again* later |
| A secret appears in the built JS | Something secret was put in a `VITE_` variable | Never do that: `VITE_` variables are compiled into public JavaScript |

---

## 7. Completion checklist

- [x] Vite + React app with routing: Dashboard, Converter, History, Currencies, 404 page
- [x] All HTTP in `services/api.js`; one `ApiError` type with user-safe messages
- [x] Loading, error (with retry) and empty states on every data view
- [x] Stale requests cancelled; previous data kept while refreshing
- [x] Money values formatted from strings, never recalculated in JavaScript
- [x] Forex dashboard: pip quotes, majors with daily change and sparklines, rate trend (4 periods, any pair), weekday activity, currency mix
- [x] Charts: crosshair tooltip, keyboard access, data-table view, validated palette, never colour-only
- [x] Design adapted from the codexrui dashboard-v62 reference; responsive down to 390px
- [x] Keyboard focus visible, skip link, reduced motion respected, text contrast ≥ 4.5:1
- [x] `npm run lint` clean, `npm run build` succeeds
- [ ] Automated frontend tests (Phase 12)
