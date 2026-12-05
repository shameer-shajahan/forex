# Phase 16 — Exchange office: margin, amount given, date filter

FXConvert can be used at an exchange office counter. The owner sets a
**margin** once; every conversion then shows what to **give the customer**,
and History shows what was given and what the office kept, for any day or
period.

---

## 1. How the numbers are calculated

```
market amount  = amount × market rate                     (rounded to 2 decimals)
amount given   = amount × market rate × (100 − margin) / 100   (rounded once, half-up)
office profit  = market amount − amount given
office rate    = market rate × (100 − margin) / 100
```

Example, margin 1.5%, a customer changes 100 USD to INR at 93.1228:

| | |
|---|---|
| Market amount | 9,312.28 INR |
| **Give the customer** | **9,172.60 INR** |
| Office profit | 139.68 INR |
| Office rate | 1 USD = 91.725958 INR |

All of this happens in Django with `Decimal` (`apps/converter/money.py`:
`amount_to_give`, `office_rate`). The amount given can never be more than the
market amount, so the profit is never negative; PostgreSQL enforces this
with a CHECK constraint too.

---

## 2. The margin is stored with each conversion

Each history row stores `margin_percent` and `amount_given` at the moment of
the conversion. Changing the margin later only affects **new** conversions;
old rows keep what the customer was really given.

Conversions made before this phase got margin 0% and
`amount_given = converted_amount` (migration `0002_office_margin`), which is
what those customers got.

---

## 3. Using it

| Where | What |
|---|---|
| **Settings** (gear icon) | Enter the margin (0 to 50, up to 2 decimals) → *Save margin* |
| **Converter** | The tag *Office margin 1.5%* shows the margin in use; the result shows *give the customer* in large type |
| **History** | Columns *Market amount*, *Given*, *Profit (margin)*. Filter by *From date* / *To date* or press **Today**. The box above the table shows the number of conversions, the office profit and the cash given, **per currency**, for everything that matches (all pages) |

Profits are never added across currencies: 141.18 INR and 1.39 EUR are
shown side by side, because "142.57" would mean nothing.

---

## 4. API

```
GET  /api/settings/                      {"margin_percent": "1.50", "updated_at": "…"}
PUT  /api/settings/  {"margin_percent": "1.5"}
```

Errors: `-1` → "The margin cannot be negative.", `60` → "The margin cannot
be more than 50%.", `1.234` → "at most 2 decimal places".

Every conversion (`POST /api/convert/`, history rows, dashboard recent
conversions) now also has:

```json
"converted_amount": "9312.28",
"margin_percent": "1.50",
"office_rate": "91.725958",
"amount_given": "9172.60",
"profit": "139.68"
```

History by date:

```
GET /api/history/?date_from=2026-12-01&date_to=2026-12-06&tz=Asia/Kolkata
```

* `date_from`, `date_to`: `YYYY-MM-DD`, both days included, between 2000 and 2100.
* `tz`: the time zone the days are counted in. The React app sends the
  browser's own (e.g. `Asia/Kolkata`), so **Today** starts at local
  midnight, not at midnight UTC. Without `tz`, UTC is used.
* The response adds a `summary`:

```json
"summary": {
  "conversions": 4,
  "by_currency": [
    {"currency": "INR", "conversions": 3, "market_amount": "38393.89",
     "amount_given": "37672.58", "profit": "721.31"},
    {"currency": "AED", "conversions": 1, "market_amount": "1101.75",
     "amount_given": "1079.72", "profit": "22.03"}
  ]
}
```

---

## 5. Files

| File | Change |
|---|---|
| `backend/apps/converter/models.py` | `OfficeSettings` (one row), `margin_percent` + `amount_given` on `ConversionHistory`, CHECK constraints |
| `backend/apps/converter/migrations/0002_office_margin.py` | New table and columns; fills in old rows |
| `backend/apps/converter/money.py` | `amount_to_give`, `office_rate` |
| `backend/apps/converter/services.py` | Margin applied in `convert_currency`; `filter_history`, `summarize_history` |
| `backend/apps/converter/serializers.py`, `views.py`, `urls.py` | `/api/settings/`, history date filter and summary |
| `backend/apps/converter/tests/test_office.py` | 27 tests: arithmetic, time zones, totals, API validation |
| `backend/requirements.txt` | `tzdata`: time-zone names on every server |
| `frontend/src/pages/Settings.jsx` | Margin form with an example |
| `frontend/src/components/ResultCard.jsx` | "Give the customer" result |
| `frontend/src/pages/History.jsx`, `components/HistoryTable.jsx` | Date filter, Today, totals, new columns |

---

## 6. Before using it with real customers

The app has **no login yet**. On the live site, anyone who has the link can
open Settings and change the margin, or delete history rows. Add login before
an office relies on these numbers.
