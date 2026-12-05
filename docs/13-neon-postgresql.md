# Phase 13 — Production Database on Neon

**Objective:** a PostgreSQL database in the cloud for the deployed app
(Phase 15), with every table created, the currency list loaded, and the app
checked against it.

**Decision:** local development keeps using the local PostgreSQL. Neon is the
production database. Section 5 shows why (request times) and how to switch
anyway.

---

## 1. What Neon gives you

| Item | Value |
|---|---|
| Server | PostgreSQL 18 (Neon), AWS **us-east-2 (Ohio)** |
| Database | `forex`, owner role `neondb_owner` |
| Connection | The **pooled** URL (host contains `-pooler`), with `sslmode=require&channel_binding=require` |
| Free tier | The database pauses when idle and wakes on the next connection (the first request after a pause is slower) |

The connection string contains the database password. It lives only in the
private `.env` outside the project, as `NEON_DATABASE_URL` (the app itself
reads `DATABASE_URL`; see section 5). On Render it will be the service's
`DATABASE_URL` environment variable.

---

## 2. Settings for a pooled connection

Neon's pooled URLs go through **PgBouncer in transaction mode**: one database
session serves many app connections in turn. Two Django features assume a
session of their own:

| Feature | Status |
|---|---|
| psycopg 3 prepared statements | Already off: Django sets `prepare_threshold=None` unless told otherwise |
| Server-side cursors (`QuerySet.iterator()`) | Turned off in `config/settings.py`: `DISABLE_SERVER_SIDE_CURSORS = True` |

Two settings that were already there matter more with Neon:

- `CONN_HEALTH_CHECKS = True`: checks a reused connection is alive, so a
  connection the paused database dropped is replaced instead of failing.
- `CONN_MAX_AGE = 60`: keeps connections open between requests. Opening one
  to Neon costs several network round trips (TLS + password exchange).

`sslmode` and `channel_binding` are passed through from the URL by
django-environ; the connection was confirmed to use SSL.

---

## 3. Currency symbols for new databases

Twelve Data sends currency names but no symbols ($, €, ₹). A database that
already had them (from the Frankfurter days) kept them, but a new one, like
Neon, got none. The symbols now ship with the code in
`backend/apps/converter/currency_symbols.json` (160 currencies, taken from
Frankfurter's list), and the Twelve Data client fills them in. 151 of the 152
Twelve Data currencies have one; BGN does not.

---

## 4. Terminal commands

Run Django commands against Neon by setting `DATABASE_URL` for one command
(from the project folder):

```bash
export DATABASE_URL="$(grep '^NEON_DATABASE_URL=' ../.env | cut -d= -f2-)"
python3 manage.py migrate          # create / update the tables
python3 manage.py sync_currencies  # load the currency list (1 Twelve Data credit)
unset DATABASE_URL                 # back to the local database
```

After `unset` (or in a new terminal), everything uses the local database again.

---

## 5. Expected output (from this machine)

```
server: PostgreSQL 18.7 · database: forex · ssl in use: True
Running migrations: 19 applied
Synced 152 currencies (0 deactivated) · 151 with symbols
```

The app was run against Neon and every endpoint worked, including a
conversion that was then deleted (production history starts empty):

| Request | Time from the development Mac |
|---|---|
| `/api/health/`, `/api/history/` | ~1.8 s |
| `/api/currencies/` | ~2.3 s |
| `/api/dashboard/` | ~3.8 s |
| `/api/rates/` (new pair, calls Twelve Data) | ~4.5 s |

Almost all of that is distance: the development server opens a new
connection for each request, and every connection needs several round trips
to Ohio. That is why local development stays on the local database. In
production, **create the Render service in the Ohio region**, next to the
database, and these become milliseconds.

To use Neon locally anyway: copy the `NEON_DATABASE_URL` value into
`DATABASE_URL` in `.env` and restart the backend.

---

## 6. Common errors and solutions

| Symptom | Cause | Fix |
|---|---|---|
| `connection failed … password authentication failed` | Password reset in Neon, or URL copied incompletely | Copy the connection string again from the Neon dashboard (Connect → pooled connection) |
| First request after a while takes several seconds longer | Free-tier database waking up | Normal; later requests are faster |
| `prepared statement … does not exist` | Prepared statements through the pooler | Do not set `prepare_threshold` in `DATABASES` OPTIONS (Django's default keeps them off) |
| Every request takes seconds | App and database far apart | Keep the backend in the same region as the database (Ohio) |

---

## 7. Completion checklist

- [x] Neon connection verified (PostgreSQL 18.7, SSL)
- [x] Settings safe for PgBouncer transaction pooling
- [x] All 19 migrations applied; `makemigrations --check` clean
- [x] 152 currencies loaded, with symbols from the bundled list
- [x] Every endpoint checked against Neon; test conversion removed
- [x] Connection string kept only in the private `.env`
- [ ] Phase 15: set `DATABASE_URL` on Render to the Neon URL, service in Ohio
