# FXConvert

**Live:** https://frontend-chi-lake-99.vercel.app

A full-stack Forex currency converter and market dashboard:
a **Django REST Framework + PostgreSQL** backend, a **React (Vite)** frontend,
and exchange rates from [Twelve Data](https://twelvedata.com/) (or, without an
API key, the [Frankfurter API](https://frankfurter.dev/)).

> Twelve Data rates are **mid-market** prices that move during trading hours;
> charts use each day's closing price. They are not the buy/sell prices a bank
> or broker would give you. The free plan allows 8 API credits a minute and
> 800 a day (one credit per currency pair fetched), so the backend caches rates.

## Features

- **Dashboard:** the major pairs quoted in pips with daily change, a rate-trend
  chart for any pair (7D / 1M / 3M / 1Y) with high, low and % change, conversions
  per weekday, currency mix, recent conversions and recently fetched rates
- **Converter:** any of the provider's fiat currencies (152 with Twelve Data), swap button, validation;
  shows the amount to **give the customer** (market amount minus the office margin), the market amount,
  the office profit, the office rate and the market rate
- **Exchange office:** set the office margin once in **Settings**; every conversion stores the margin
  it was made with, the amount given and the profit
- **History (transactions):** for each transaction the cash **in** (received), cash **out** (given),
  **profit** and **margin**; filter by currency and **by date** (Today button); per-currency totals of
  in, out, profit and average margin for the chosen period; delete
- **Currencies:** search, plus a quick rate lookup for any pair
- **Error handling:** invalid input, provider timeout or outage, rate limits, database
  errors, network errors and empty responses all produce clear messages, never tracebacks;
  rate-limited panels count down and retry by themselves

## Status

| Phase | Status |
|---|---|
| 1. Planning and architecture | ✅ [docs/01](docs/01-planning-and-architecture.md) |
| 2. Django project setup | ✅ [docs/02](docs/02-django-project-setup.md) |
| 3–5. Models, rate-provider service layer, REST API (+ dashboard API) | ✅ [docs/03-05](docs/03-05-backend-models-services-api.md) |
| 6. Postman collection | ⏳ curl and Postman steps are in docs/03-05; collection file not exported yet |
| 7–10. React app, pages, dashboard, history | ✅ [docs/07-10](docs/07-10-frontend-dashboard.md) |
| 11. Error-handling review | ✅ [docs/11](docs/11-error-handling.md) |
| 12. Test suites | backend: 133 tests ✅ · frontend: next |
| 13. PostgreSQL in production (Neon) | ✅ [docs/13](docs/13-neon-postgresql.md) |
| 14. Git and GitHub | ✅ [github.com/shameer-shajahan/forex](https://github.com/shameer-shajahan/forex) |
| 15. Deploy to Render + Vercel | ✅ [docs/15](docs/15-deployment.md) |
| 16. Exchange office: margin, cash in / out, profit, date filter | ✅ [docs/16](docs/16-exchange-office.md) |

## Tech stack

- **Backend:** Python 3.13, Django 5.2 LTS, Django REST Framework, PostgreSQL 17 (psycopg 3), Requests
- **Exchange rates:** Twelve Data (`FX_PROVIDER=twelvedata`, the default) or Frankfurter (`FX_PROVIDER=frankfurter`)
- **Frontend:** React 19, Vite, React Router, Axios, Lucide icons
- **Deployment:** Vercel (frontend, proxies `/api`), Render (API, Ohio), Neon (PostgreSQL, Ohio): see [docs/15](docs/15-deployment.md)

## Run it locally

Requirements: Python 3.12+, Node 20.19+ (or 22.12+), PostgreSQL running locally.

**1. Backend** (terminal 1)

```bash
cd backend
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # then fill in DJANGO_SECRET_KEY, DATABASE_URL and TWELVEDATA_API_KEY
python manage.py migrate
python manage.py test
python manage.py runserver 127.0.0.1:8001    # http://127.0.0.1:8001/api/health/
```

Shortcut: you can also run any of these from the project folder, without
`cd backend` or activating the virtualenv. The root `manage.py` changes to
`backend/` and restarts under the project's `.venv` (it looks in the same three
places as `.env`, see below):

```bash
python3 manage.py runserver 1200
```

Local layout: `.env` can live in `backend/`, in the project folder, or one level
above it, outside the repository (settings.py reads the first one it finds). The
author's machine keeps `.env` and `.venv` outside the project folder:

```
forex/            workspace (never committed)
├── .env          backend secrets
├── .venv         Python virtualenv
└── forex/        the project (git repository)
    ├── backend/  docs/  frontend/
    └── .gitignore  README.md
```

A virtualenv cannot be moved: if you move `.venv`, recreate it with
`python3.13 -m venv --clear .venv` and reinstall the requirements.

Full setup, including creating the PostgreSQL role, is in
[docs/02-django-project-setup.md](docs/02-django-project-setup.md).

**2. Frontend** (terminal 2)

```bash
cd frontend
npm install
cp .env.example .env.local    # set VITE_API_PROXY_TARGET to the backend's address
npm run dev                   # http://127.0.0.1:5173
```

The Vite dev server forwards `/api` to Django, so no CORS setup is needed in development.

## API

| Method       | Path                                            | Purpose                                                                         |
| ------------ | ----------------------------------------------- | ------------------------------------------------------------------------------- |
| GET          | `/api/health/`                                | Server and database check                                                       |
| GET          | `/api/currencies/`                            | Supported currencies                                                            |
| GET          | `/api/rates/?from=USD&to=AED`                 | Current rate and inverse rate                                                   |
| GET          | `/api/rates/history/?from=EUR&to=USD&days=30` | Daily rates with high, low and % change                                         |
| GET          | `/api/market/majors/`                         | The 7 major pairs with daily change and 14-day trend                            |
| POST         | `/api/convert/`                               | Convert at the market rate minus the office margin, and save to history         |
| GET          | `/api/history/`                               | Paginated history (`page`, `page_size`, `from_currency`, `to_currency`, `date_from`, `date_to`, `tz`) with per-currency in / out / profit totals |
| GET / PUT    | `/api/settings/`                              | The office margin (`{"margin_percent": "1.50"}`)                                |
| GET / DELETE | `/api/history/<id>/`                          | One conversion                                                                  |
| GET          | `/api/dashboard/`                             | Statistics                                                                      |

Errors always have the form `{"error": {"code", "message", "details"}}`. Details
and example responses are in [docs/03-05](docs/03-05-backend-models-services-api.md).

## Project layout

```
backend/
  config/            settings (environment-driven), root URLs, WSGI/ASGI
  common/            shared error handling, pagination, health check
  apps/converter/    currencies, rates, conversions, history, market data
  apps/dashboard/    statistics
frontend/
  src/services/      the API client (all HTTP lives here)
  src/hooks/         data loading (useApi), shared currency list
  src/pages/         Dashboard, Converter, History, Currencies
  src/components/    cards, charts, forms, tables
docs/                one guide per development phase
```
