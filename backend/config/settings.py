"""
Django settings for the FXConvert backend.

Every environment-specific value (secrets, hosts, database, CORS origins)
comes from environment variables, following the twelve-factor app approach:

* Local development: values are read from a ``.env`` file (git-ignored),
  in ``backend/``, the project folder, or the folder that contains the
  project (so secrets can sit outside the repository entirely).
* Production (Render): values are set in the Render dashboard.

Real environment variables always take priority over the ``.env`` file.
See ``.env.example`` for a description of every variable.
"""

from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()

# Where a local .env file may live, nearest first. Only the first one found is
# read. Stopping two levels above backend/ keeps the search predictable: it
# never wanders up into the home folder and picks up an unrelated .env.
ENV_FILE_CANDIDATES = [
    BASE_DIR / ".env",                # forex/backend/.env
    BASE_DIR.parent / ".env",         # forex/.env (project folder)
    BASE_DIR.parent.parent / ".env",  # ../.env (outside the project folder)
]
ENV_FILE = next((path for path in ENV_FILE_CANDIDATES if path.is_file()), None)

# Variables that are already set in the environment are NOT overwritten,
# so values set by the host always win. No file at all is fine in production.
if ENV_FILE is not None:
    environ.Env.read_env(ENV_FILE)


# ---------------------------------------------------------------------------
# Core security
# ---------------------------------------------------------------------------

# Required. Django refuses to start (ImproperlyConfigured) if it is missing,
# which is exactly what we want: no silent fallback to an insecure key.
SECRET_KEY = env("DJANGO_SECRET_KEY")

# Secure by default: DEBUG is off unless explicitly turned on.
DEBUG = env.bool("DJANGO_DEBUG", default=False)

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# Render injects the service's public host name (e.g. fxconvert-api.onrender.com).
RENDER_EXTERNAL_HOSTNAME = env("RENDER_EXTERNAL_HOSTNAME", default=None)
if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    # Must be listed before django.contrib.staticfiles so that `runserver`
    # serves static files the same way production does.
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "corsheaders",
    # Local apps
    "apps.converter",
    "apps.dashboard",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Serves collected static files (admin CSS/JS) efficiently in production.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # Must run before any middleware that can generate a response
    # (e.g. CommonMiddleware), so CORS headers are always added.
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# ---------------------------------------------------------------------------
# Database (PostgreSQL only)
# ---------------------------------------------------------------------------
# DATABASE_URL format: postgresql://USER:PASSWORD@HOST:PORT/NAME
# We deliberately do not fall back to SQLite: SQLite has no true DECIMAL
# column type, and this project stores money values.

DATABASES = {
    "default": env.db("DATABASE_URL"),
}
# Keep connections open for reuse instead of reconnecting on every request.
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
# Before reusing a connection, check it is still alive (e.g. after a DB restart,
# or after Neon's free tier has paused the database while it was idle).
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
# Neon's "-pooler" URLs go through PgBouncer in transaction mode, where one
# database session can serve several of our connections in turn. Server-side
# cursors (used by QuerySet.iterator()) live in a session, so turn them off;
# a normal PostgreSQL loses nothing that matters for an app this size.
# (Django already disables psycopg's prepared statements, the other pitfall.)
DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------------------
# Password validation (used by the Django admin login)
# ---------------------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ---------------------------------------------------------------------------
# Internationalisation and time
# ---------------------------------------------------------------------------
# Timestamps are stored in UTC; the React app converts them to the
# user's local time zone for display.

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True


# ---------------------------------------------------------------------------
# Static files (only the Django admin uses them; React is deployed separately)
# ---------------------------------------------------------------------------

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        # In production, WhiteNoise serves compressed files with hashed names
        # (cache-busting). That needs `collectstatic`, so in development we
        # use Django's plain storage instead.
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        ),
    },
}

# Tie WhiteNoise's mode to the configured DEBUG value. (The test runner
# forces DEBUG=False at runtime, which would otherwise make WhiteNoise expect
# `collectstatic` output during tests.)
WHITENOISE_AUTOREFRESH = DEBUG


# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------

REST_FRAMEWORK = {
    # The API is public (no user accounts). With no authentication classes,
    # DRF never performs session-based CSRF checks on API requests.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    # The API accepts JSON request bodies only.
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    # The browsable HTML API is handy while developing; production is JSON-only.
    "DEFAULT_RENDERER_CLASSES": (
        [
            "rest_framework.renderers.JSONRenderer",
            "rest_framework.renderers.BrowsableAPIRenderer",
        ]
        if DEBUG
        else ["rest_framework.renderers.JSONRenderer"]
    ),
    # One consistent error format for every failure (see common/exceptions.py).
    "EXCEPTION_HANDLER": "common.exceptions.api_exception_handler",
    # Send Decimal values as JSON strings ("367.25"), never as floats.
    "COERCE_DECIMAL_TO_STRING": True,
    # List endpoints return {"count", "next", "previous", "results"}.
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardPagination",
    # Rate limiting: only views that declare `throttle_scope` are limited.
    # The "upstream" scope protects endpoints that may call the rate provider.
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "upstream": env("API_THROTTLE_UPSTREAM", default="60/min"),
    },
}


# ---------------------------------------------------------------------------
# Exchange-rate provider (Twelve Data or Frankfurter) and caching
# ---------------------------------------------------------------------------

# Which service supplies exchange rates: "twelvedata" (market rates, needs an
# API key) or "frankfurter" (daily reference rates, no key needed).
FX_PROVIDER = env("FX_PROVIDER", default="twelvedata").strip().lower()
FX_PROVIDERS = ("twelvedata", "frankfurter")
if FX_PROVIDER not in FX_PROVIDERS:
    raise ImproperlyConfigured(f"FX_PROVIDER must be one of {', '.join(FX_PROVIDERS)}, not {FX_PROVIDER!r}.")

# Twelve Data (https://twelvedata.com). The key is sent in a request header,
# never in the URL, so it does not end up in logs.
TWELVEDATA_API_KEY = env("TWELVEDATA_API_KEY", default="").strip()
TWELVEDATA_BASE_URL = env("TWELVEDATA_BASE_URL", default="https://api.twelvedata.com")
TWELVEDATA_TIMEOUT_SECONDS = env.float("TWELVEDATA_TIMEOUT_SECONDS", default=8.0)
if FX_PROVIDER == "twelvedata" and not TWELVEDATA_API_KEY:
    raise ImproperlyConfigured(
        "TWELVEDATA_API_KEY is not set. Get a key at https://twelvedata.com/account/api-keys "
        "and add it to .env, or set FX_PROVIDER=frankfurter to use Frankfurter instead."
    )

# Frankfurter (https://frankfurter.dev), no API key needed.
FRANKFURTER_BASE_URL = env("FRANKFURTER_BASE_URL", default="https://api.frankfurter.dev/v2")
# Give up on a Frankfurter request after this many seconds.
FRANKFURTER_TIMEOUT_SECONDS = env.float("FRANKFURTER_TIMEOUT_SECONDS", default=8.0)

# How long a fetched rate is reused before asking the provider again.
FX_RATE_CACHE_TTL_SECONDS = env.int("FX_RATE_CACHE_TTL_SECONDS", default=3600)
# How often the currency list is refreshed from the provider.
FX_CURRENCY_SYNC_INTERVAL_SECONDS = env.int("FX_CURRENCY_SYNC_INTERVAL_SECONDS", default=86400)
# How long market data (major pairs board, rate history charts) is cached.
FX_MARKET_CACHE_TTL_SECONDS = env.int("FX_MARKET_CACHE_TTL_SECONDS", default=1800)

# In-process memory cache: used for market data and DRF throttling counters.
# Each Gunicorn worker has its own copy, which is fine for this workload.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "fxconvert",
    }
}


# ---------------------------------------------------------------------------
# CORS: which browser origins (the React app) may call the API
# ---------------------------------------------------------------------------

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
# Only the API is meant to be called cross-origin, not the admin.
CORS_URLS_REGEX = r"^/api/.*$"


# ---------------------------------------------------------------------------
# Production security (active whenever DEBUG is False)
# ---------------------------------------------------------------------------

if not DEBUG:
    # Render terminates HTTPS at its proxy and forwards requests over plain
    # HTTP, marking the original scheme in this header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
    # Let the platform's internal health check use plain HTTP.
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # HSTS tells browsers to use HTTPS only. Start small, raise it once
    # HTTPS is confirmed to work (e.g. 31536000 = one year).
    SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS", default=3600)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True


# ---------------------------------------------------------------------------
# Logging: everything goes to the console (stdout/stderr).
# Render collects console output and shows it in the service's Logs tab.
# ---------------------------------------------------------------------------

LOG_LEVEL = env("DJANGO_LOG_LEVEL", default="INFO").upper()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "{asctime} [{levelname}] {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        # Only log server errors (5xx). Client errors (4xx) are expected
        # traffic, e.g. a user typing an invalid amount, not something to fix.
        "django.request": {"level": "ERROR"},
        # Our own code: apps.converter.*, apps.dashboard.*, common.*
        "apps": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "common": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}
