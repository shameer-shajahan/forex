# Phase 2 — Django Project Setup

**Objective:** a running Django 5.2 + DRF backend connected to PostgreSQL, with
environment-based configuration, CORS, logging, one consistent JSON error
format, a health-check endpoint and passing tests. No business features yet:
this phase is the foundation every later phase builds on.

---

## 1. Files created

| File | Purpose |
|---|---|
| `backend/requirements.txt` | Pinned direct dependencies (each line has a comment explaining why) |
| `backend/.env.example` | Documented template of every environment variable (committed to git) |
| `backend/.env` | Your real local values: secret key, DB password (**git-ignored**) |
| `backend/manage.py` | Django's command-line entry point (generated) |
| `backend/config/settings.py` | All settings, read from environment variables |
| `backend/config/urls.py` | Root URL routes + JSON 404/500 handlers |
| `backend/config/wsgi.py`, `asgi.py` | Server entry points (Gunicorn uses `wsgi.py`) |
| `backend/common/exceptions.py` | `ApplicationError` base class + the DRF exception handler (standard error JSON) |
| `backend/common/views.py` | `GET /api/health/` + JSON error pages |
| `backend/common/tests.py` | 11 tests for the above |
| `backend/apps/converter/` | Converter app skeleton (`apps.py`, `urls.py`, stubs filled in Phases 3–5) |
| `backend/apps/dashboard/` | Dashboard app skeleton (no models: it only reads converter data) |
| `.gitignore` | Keeps `.env`, `.venv/`, `node_modules/` etc. out of git |

---

## 2. Key code explained

### 2.1 Settings come from the environment (`config/settings.py`)

```python
env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")   # never overwrites real env vars
SECRET_KEY = env("DJANGO_SECRET_KEY")      # required: crash if missing
DEBUG = env.bool("DJANGO_DEBUG", default=False)
DATABASES = {"default": env.db("DATABASE_URL")}
```

- **One settings file, different environments.** The *code* is identical on
  your laptop and on Render; only the *environment variables* differ. This is
  the "twelve-factor app" principle, and it is why there is no
  `settings_dev.py` / `settings_prod.py` split.
- **Fail fast.** If `DJANGO_SECRET_KEY` is missing, Django stops immediately with
  `ImproperlyConfigured`. A silent fallback key would be a security hole in production.
- **Secure defaults.** `DEBUG` is `False` unless you turn it on, so a forgotten
  variable cannot accidentally expose debug pages in production.
- **`DATABASE_URL`** is one string that holds the user, password, host, port and
  database name. Neon and Render both hand you exactly this, so production
  setup is copy-paste.

### 2.2 Production security block

```python
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600
```

Render handles HTTPS at its proxy and forwards plain HTTP to Django, adding the
header `X-Forwarded-Proto: https`. `SECURE_PROXY_SSL_HEADER` tells Django to
trust that header; without it, `SECURE_SSL_REDIRECT` would redirect forever.

### 2.3 Django REST Framework configuration

| Setting | Why |
|---|---|
| `DEFAULT_AUTHENTICATION_CLASSES: []` | Public API, no logins. Side effect: DRF never runs session CSRF checks, so the React app can `POST` without CSRF tokens. |
| `DEFAULT_PARSER_CLASSES: [JSONParser]` | The API accepts JSON bodies only. |
| Renderers | Browsable HTML API in development, JSON only in production. |
| `EXCEPTION_HANDLER` | Our handler in `common/exceptions.py`, so every error has one shape. |
| `COERCE_DECIMAL_TO_STRING: True` | `Decimal("367.25")` is sent as `"367.25"`, not as a float. |

### 2.4 One error format everywhere (`common/exceptions.py`)

DRF calls `api_exception_handler(exc, context)` whenever a view raises an
exception. It handles five cases in order:

1. **`ApplicationError`**: our own expected failures (Phase 4 will add
   `UpstreamTimeout`, `UpstreamUnavailable`, …). Each subclass carries its
   HTTP status, error code and a user-safe message. **Services raise them; the
   handler turns them into responses.** Services never build HTTP responses.
2. **Django's `Http404` / `PermissionDenied`**: replaced with generic messages,
   because Django's text can leak model names ("No ConversionHistory matches…").
3. **DRF exceptions** (validation 400, 405, 429…): DRF's default handler runs
   first so headers like `Retry-After` survive, then the body is reshaped.
4. **`DatabaseError`**: logged with full traceback, client gets a generic 503.
5. **Anything else**: a bug. Logged with full traceback; client gets a generic 500.

`set_rollback()` makes sure a half-finished database transaction is rolled back
when an error is turned into a response.

### 2.5 Health check (`common/views.py`)

`GET /api/health/` runs `SELECT 1` against PostgreSQL. It answers 200 when the
app and database are up, and 503 otherwise. Render will call it after each
deploy to decide whether the new version is healthy.

### 2.6 Logging

Everything is logged to the console. Render captures console output and shows
it in the service's **Logs** tab, so no log files are needed. Our own loggers
are named after modules (`logging.getLogger(__name__)` → `common.exceptions`,
`apps.converter.services`), and `DJANGO_LOG_LEVEL` controls how much they
print. `django.request` logs only 5xx errors; 4xx responses are normal user
mistakes, not something to fix.

### 2.7 Why the apps live in `apps/`

Each app's `AppConfig.name` is the full dotted path (`"apps.converter"`), while
`label = "converter"` keeps migration names and admin URLs short.

---

## 3. Terminal commands (to reproduce from scratch)

```bash
cd ~/Desktop/forex
mkdir backend && cd backend

# Virtual environment with Python 3.13
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# PostgreSQL: dedicated role + database (Homebrew Postgres runs as your macOS user)
psql -d postgres -c "CREATE ROLE fxconvert WITH LOGIN PASSWORD 'choose-a-password' CREATEDB;"
psql -d postgres -c "CREATE DATABASE fxconvert OWNER fxconvert;"
#   CREATEDB is needed because `manage.py test` creates a throw-away test_fxconvert database.

# Configuration
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(50))"   # paste into DJANGO_SECRET_KEY
#   ...and put the password you chose into DATABASE_URL

# Verify
python manage.py check
python manage.py migrate
python manage.py test
python manage.py createsuperuser        # optional: log in at /admin/
python manage.py runserver              # http://127.0.0.1:8000
```

> On this machine port 8000 was already used by another process, so the
> verification below used `python manage.py runserver 8001`.

How the skeleton was generated (for reference):

```bash
django-admin startproject config .
mkdir -p apps/converter apps/dashboard common
touch apps/__init__.py common/__init__.py
python manage.py startapp converter apps/converter
python manage.py startapp dashboard apps/dashboard
```

---

## 4. API testing

### curl

```bash
curl -i http://127.0.0.1:8001/api/health/
curl -i -X POST http://127.0.0.1:8001/api/health/
curl -i -X OPTIONS http://127.0.0.1:8001/api/health/ \
     -H "Origin: http://localhost:5173" -H "Access-Control-Request-Method: POST"
```

### Postman

1. New request → `GET` → `http://127.0.0.1:8001/api/health/` → **Send**.
2. Change the method to `POST` → **Send**: you should get the 405 error shape.
3. Add header `Origin: http://localhost:5173` and look for
   `Access-Control-Allow-Origin` in the response headers.

### Browser

Open `http://127.0.0.1:8001/api/health/`: with `DEBUG=True` you get DRF's
browsable API page. Production returns plain JSON.

---

## 5. Expected output (actual results from this machine)

```text
$ python manage.py check
System check identified no issues (0 silenced).

$ python manage.py test
Found 11 test(s).
Ran 11 tests in 0.019s
OK

GET  /api/health/   → 200 {"status":"ok","database":"ok"}
POST /api/health/   → 405 {"error":{"code":"method_not_allowed","message":"Method \"POST\" not allowed."}}
OPTIONS from http://localhost:5173 → 200, access-control-allow-origin: http://localhost:5173
GET from https://evil.example      → no access-control-allow-origin header (browser blocks it)
GET /admin/login/                  → 200, admin CSS → 200
```

Production mode (`DJANGO_DEBUG=False DJANGO_ALLOWED_HOSTS=fxconvert-api.onrender.com`):

```text
$ python manage.py check --deploy
WARNINGS:
?: (security.W021) You have not set the SECURE_HSTS_PRELOAD setting to True...
System check identified 1 issue (0 silenced).

$ python manage.py collectstatic --noinput
154 static files copied to '.../staticfiles', 444 post-processed.
```

W021 is **intentional**. HSTS *preload* puts the domain into browsers' built-in
"HTTPS only" list, and getting it removed takes months. Enable it only on a
domain you own long-term (not on a shared `*.onrender.com` host name).

---

## 6. Common errors and solutions

| Error | Cause | Fix |
|---|---|---|
| `ImproperlyConfigured: Set the DJANGO_SECRET_KEY environment variable` | `.env` missing, or in the wrong folder | Put `.env` in `backend/` (next to `manage.py`), in the project folder, or one level above the project folder: `cp .env.example .env` |
| `connection to server at "localhost", port 5432 failed: Connection refused` | PostgreSQL is not running | `brew services start postgresql@17` |
| `FATAL: password authentication failed for user "fxconvert"` | Password in `DATABASE_URL` does not match the role | `psql -d postgres -c "ALTER ROLE fxconvert PASSWORD 'new';"` and update `.env`. URL-encode special characters in passwords (`@` → `%40`). |
| `FATAL: database "fxconvert" does not exist` | Database not created | `psql -d postgres -c "CREATE DATABASE fxconvert OWNER fxconvert;"` |
| `Got an error creating the test database: permission denied to create database` | Role lacks `CREATEDB` | `psql -d postgres -c "ALTER ROLE fxconvert CREATEDB;"` |
| `Error: That port is already in use.` | Another server on port 8000 | `python manage.py runserver 8001`, or find it with `lsof -i :8000` |
| `ModuleNotFoundError: No module named 'environ'` (or `django`) | Virtualenv not active | `source .venv/bin/activate` (prompt shows `(.venv)`) |
| `bad interpreter: .../.venv/bin/python: no such file or directory` | The `.venv` folder was moved; a virtualenv stores its absolute path | Recreate it where it now lives: `python3.13 -m venv --clear .venv`, then `source .venv/bin/activate` and `pip install -r requirements.txt` from `backend/` |
| `DisallowedHost: Invalid HTTP_HOST header` | Host not in `DJANGO_ALLOWED_HOSTS` | Add it (comma-separated, no spaces, no `https://`) |
| Secret key "changes" or gets cut off | Key contains `$` or `#` | Generate with `secrets.token_urlsafe(50)` (only `A-Z a-z 0-9 - _`) |
| Browser console: `blocked by CORS policy` | Frontend origin not allowed | Add the exact origin to `CORS_ALLOWED_ORIGINS` (scheme + host + port, **no trailing slash**) |
| `ValueError: Missing staticfiles manifest entry` | Production mode without `collectstatic` | Run `python manage.py collectstatic` (the Render build step will do it) |

---

## 7. Completion checklist

- [x] Virtualenv with Python 3.13, pinned `requirements.txt`
- [x] Django 5.2 LTS project with `config/`, `apps/converter`, `apps/dashboard`, `common/`
- [x] All configuration from environment variables; `.env.example` documents each one
- [x] Dedicated PostgreSQL role + database; `migrate` applied the built-in tables
- [x] DRF configured: JSON-only input, decimals as strings, custom exception handler
- [x] CORS limited to the React dev server origin, and only for `/api/`
- [x] Console logging, with our own loggers controlled by `DJANGO_LOG_LEVEL`
- [x] `GET /api/health/` checks the database
- [x] 11 tests pass against a real PostgreSQL test database
- [x] `check --deploy` passes except the intentional HSTS-preload warning
- [x] `collectstatic` works with WhiteNoise's production storage
