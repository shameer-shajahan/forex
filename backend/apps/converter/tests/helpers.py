"""Shared test helpers: fake HTTP responses and fake Frankfurter clients."""

from datetime import date
from decimal import Decimal

import requests

from apps.converter.frankfurter import RatePoint
from apps.converter.models import Currency

CURRENCY_NAMES = {
    "USD": "United States Dollar",
    "AED": "United Arab Emirates Dirham",
    "EUR": "Euro",
    "GBP": "British Pound",
    "JPY": "Japanese Yen",
}


def create_currencies(*codes):
    """Create currencies in the test DB (fresh, so no sync with Frankfurter is attempted)."""
    for code in codes or CURRENCY_NAMES:
        Currency.objects.create(currency_code=code, currency_name=CURRENCY_NAMES.get(code, code))


def fake_response(status_code=200, text=""):
    """A real requests.Response object with the given status and raw body."""
    response = requests.Response()
    response.status_code = status_code
    response._content = text.encode()
    response.url = "https://api.frankfurter.dev/v2/test"
    return response


def rate_json(base, quote, rate, day="2026-12-04"):
    """Raw JSON text, as Frankfurter sends it (the rate is a bare JSON number)."""
    return f'{{"date": "{day}", "base": "{base}", "quote": "{quote}", "rate": {rate}}}'


class StubClient:
    """Stands in for FrankfurterClient in service tests and counts calls."""

    def __init__(self, rate="3.6725", rate_date=date(2026, 12, 4), series=None, currencies=None):
        self.rate = Decimal(rate)
        self.rate_date = rate_date
        self.series = series or {}
        self.currencies = currencies or []
        self.calls = []

    def get_rate(self, base, quote):
        self.calls.append(("rate", base, quote))
        return RatePoint(base=base, quote=quote, rate=self.rate, date=self.rate_date)

    def get_time_series(self, base, quotes, start, end=None):
        self.calls.append(("series", base, tuple(quotes)))
        return [
            RatePoint(base=base, quote=quote, rate=Decimal(rate), date=date.fromisoformat(day))
            for quote in quotes
            for day, rate in self.series.get((base, quote), [])
        ]

    def get_currencies(self):
        self.calls.append(("currencies",))
        return self.currencies
