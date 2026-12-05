"""
End-to-end API tests: HTTP request -> view -> serializer -> service -> DB.

Only the network is faked: requests.Session.get is patched, so the real
Frankfurter client code (parsing, error mapping) runs in every test. The same
flows with Twelve Data as the provider are in test_twelvedata.py.
"""

from datetime import date
from decimal import Decimal
from unittest import mock

import requests
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from apps.converter.models import ConversionHistory

from .helpers import create_currencies, fake_response, rate_json


class FakeFrankfurter:
    """Routes fake HTTP calls by URL, like a tiny Frankfurter server."""

    def __init__(self):
        self.rates = {("USD", "AED"): "3.6725", ("EUR", "USD"): "1.0823", ("USD", "EUR"): "0.92401"}
        self.calls = 0

    def __call__(self, url, params=None, timeout=None):
        self.calls += 1
        path = url.split("/v2", 1)[1]
        if path.startswith("/rate/"):
            _, _, base, quote = path.split("/")
            if (base, quote) in self.rates:
                return fake_response(200, rate_json(base, quote, self.rates[(base, quote)]))
            return fake_response(422, '{"status": 422, "message": "invalid currency"}')
        if path == "/rates":
            points = [
                rate_json(params["base"], quote, rate, day)
                for quote in params["quotes"].split(",")
                for day, rate in [("2026-12-04", "1.0000"), ("2026-12-05", "1.0100")]
            ]
            return fake_response(200, "[" + ",".join(points) + "]")
        return fake_response(404, '{"status": 404, "message": "not found"}')


@override_settings(FX_PROVIDER="frankfurter")
class ApiTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # throttling counters and market data live in the cache
        create_currencies("USD", "AED", "EUR", "GBP", "JPY")
        self.frankfurter = FakeFrankfurter()
        patcher = mock.patch("apps.converter.frankfurter.requests.Session.get", side_effect=self.frankfurter)
        self.http_get = patcher.start()
        self.addCleanup(patcher.stop)

    def convert(self, **overrides):
        payload = {"from_currency": "USD", "to_currency": "AED", "amount": "100"}
        payload.update(overrides)
        return self.client.post("/api/convert/", payload, format="json")


class CurrencyAndRateEndpointTests(ApiTestCase):
    def test_currency_list(self):
        response = self.client.get("/api/currencies/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([c["currency_code"] for c in response.json()], ["AED", "EUR", "GBP", "JPY", "USD"])
        self.assertEqual(
            response.json()[0],
            {"currency_code": "AED", "currency_name": "United Arab Emirates Dirham", "symbol": ""},
        )

    def test_rate_lookup_normalises_codes_and_returns_decimal_strings(self):
        response = self.client.get("/api/rates/", {"from": "usd", "to": " aed "})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["from_currency"], "USD")
        self.assertEqual(body["exchange_rate"], "3.6725")
        self.assertEqual(body["inverse_rate"], "0.2722940776038121")
        self.assertEqual(body["rate_date"], "2026-12-04")

    def test_rate_lookup_validation(self):
        cases = {
            "missing parameters": ({}, "from_currency"),
            "unsupported currency": ({"from": "USD", "to": "XYZ"}, "to_currency"),
            "same currency": ({"from": "USD", "to": "USD"}, "to_currency"),
            "not a code": ({"from": "US1", "to": "AED"}, "from_currency"),
        }
        for name, (params, field) in cases.items():
            with self.subTest(name):
                response = self.client.get("/api/rates/", params)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["code"], "validation_error")
                self.assertIn(field, response.json()["error"]["details"])
        self.assertEqual(self.frankfurter.calls, 0)  # invalid input never reaches the provider


class ConvertEndpointTests(ApiTestCase):
    def test_convert_returns_201_and_saves_history(self):
        response = self.convert()

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["amount"], "100.00")
        self.assertEqual(body["exchange_rate"], "3.6725")
        self.assertEqual(body["converted_amount"], "367.25")
        self.assertEqual(body["rate_date"], "2026-12-04")
        record = ConversionHistory.objects.get(pk=body["id"])
        self.assertEqual(record.converted_amount, Decimal("367.25"))

    def test_invalid_amounts_are_rejected(self):
        for amount in ["0", "-5", "abc", "", None, "1.005", "1000000000.01", "NaN", "Infinity"]:
            with self.subTest(amount=amount):
                response = self.convert(amount=amount)
                self.assertEqual(response.status_code, 400)
                self.assertIn("amount", response.json()["error"]["details"])
        self.assertEqual(ConversionHistory.objects.count(), 0)

    def test_json_number_amount_is_accepted(self):
        response = self.convert(amount=2500.5)
        self.assertEqual(response.json()["amount"], "2500.50")

    def test_malformed_json(self):
        response = self.client.post("/api/convert/", '{"amount":', content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "parse_error")

    def test_provider_failures_map_to_safe_errors(self):
        cases = [
            (requests.Timeout("read timed out after 8s"), 504, "upstream_timeout"),
            (requests.ConnectionError("Name or service not known"), 503, "upstream_unavailable"),
            (fake_response(500, "Internal Server Error"), 503, "upstream_unavailable"),
            (fake_response(200, "<html>maintenance</html>"), 502, "upstream_bad_response"),
            (fake_response(200, ""), 502, "upstream_bad_response"),
        ]
        for outcome, status_code, code in cases:
            with self.subTest(code=code, outcome=repr(outcome)):
                cache.clear()
                self.http_get.side_effect = outcome if isinstance(outcome, Exception) else None
                self.http_get.return_value = outcome
                with self.assertLogs("apps.converter.frankfurter"), self.assertLogs("django.request", "ERROR"):
                    response = self.convert()
                self.assertEqual(response.status_code, status_code)
                error = response.json()["error"]
                self.assertEqual(error["code"], code)
                # Internal details never reach the client.
                self.assertNotIn("timed out after", error["message"])
                self.assertNotIn("html", error["message"])
        self.assertEqual(ConversionHistory.objects.count(), 0)

    def test_pair_unknown_to_provider_returns_404(self):
        with self.assertLogs("apps.converter.frankfurter", "INFO"):
            response = self.convert(from_currency="GBP", to_currency="JPY")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "rate_not_available")

    def test_cached_rate_avoids_second_provider_call(self):
        self.convert()
        self.convert()
        self.assertEqual(self.frankfurter.calls, 1)

    def test_throttling(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"upstream": "2/min"}):
            statuses = [self.convert().status_code for _ in range(3)]
        self.assertEqual(statuses, [201, 201, 429])


class HistoryEndpointTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        for i in range(12):
            ConversionHistory.objects.create(
                from_currency="USD" if i % 2 else "EUR",
                to_currency="AED" if i % 2 else "USD",
                amount=Decimal(i + 1),
                exchange_rate=Decimal("3.6725"),
                converted_amount=Decimal(i + 1) * Decimal("3.6725"),
                amount_given=Decimal(i + 1) * Decimal("3.6725"),
                rate_date=date(2026, 12, 4),
            )

    def test_paginated_newest_first(self):
        response = self.client.get("/api/history/")

        body = response.json()
        self.assertEqual(body["count"], 12)
        self.assertEqual(len(body["results"]), 10)
        self.assertIsNotNone(body["next"])
        ids = [row["id"] for row in body["results"]]
        self.assertEqual(ids, sorted(ids, reverse=True))

    def test_page_size_and_filter(self):
        response = self.client.get("/api/history/", {"from_currency": "usd", "to_currency": "AED", "page_size": 4})

        body = response.json()
        self.assertEqual(body["count"], 6)
        self.assertEqual(len(body["results"]), 4)
        self.assertTrue(all(r["from_currency"] == "USD" for r in body["results"]))

    def test_delete(self):
        record = ConversionHistory.objects.first()

        self.assertEqual(self.client.delete(f"/api/history/{record.pk}/").status_code, 204)
        response = self.client.get(f"/api/history/{record.pk}/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["message"], "Not found.")


class MarketEndpointTests(ApiTestCase):
    def test_rate_history(self):
        response = self.client.get("/api/rates/history/", {"from": "EUR", "to": "USD", "days": 30})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["points"], [{"date": "2026-12-04", "rate": "1"}, {"date": "2026-12-05", "rate": "1.01"}])
        self.assertEqual(body["change_percent"], "1.00")

    def test_rate_history_days_validation(self):
        response = self.client.get("/api/rates/history/", {"from": "EUR", "to": "USD", "days": 3})
        self.assertEqual(response.status_code, 400)
        self.assertIn("days", response.json()["error"]["details"])

    def test_major_pairs(self):
        response = self.client.get("/api/market/majors/")

        self.assertEqual(response.status_code, 200)
        first = response.json()[0]
        self.assertEqual(first["pair"], "EUR/USD")
        self.assertEqual(first["rate"], "1.01")
        self.assertEqual(first["change_percent"], "1.00")
        self.assertEqual(len(first["history"]), 2)
