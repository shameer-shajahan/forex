"""Tests for the Frankfurter HTTP client, using a fake requests session (no network)."""

from datetime import date
from decimal import Decimal
from unittest import mock

import requests
from django.test import SimpleTestCase

from apps.converter.frankfurter import (
    FrankfurterClient,
    RateNotAvailable,
    UpstreamBadResponse,
    UpstreamTimeout,
    UpstreamUnavailable,
)

from .helpers import fake_response, rate_json


class FrankfurterClientTests(SimpleTestCase):
    def setUp(self):
        self.session = mock.MagicMock()
        self.client = FrankfurterClient(
            base_url="https://api.frankfurter.dev/v2", timeout=5, session=self.session
        )

    def respond(self, status_code=200, text=""):
        self.session.get.return_value = fake_response(status_code, text)

    # -- success ---------------------------------------------------------

    def test_get_rate_parses_rate_as_exact_decimal(self):
        self.respond(text=rate_json("USD", "AED", "3.6725"))

        point = self.client.get_rate("USD", "AED")

        self.assertIsInstance(point.rate, Decimal)
        self.assertEqual(point.rate, Decimal("3.6725"))
        self.assertEqual(point.date, date(2026, 12, 4))
        self.session.get.assert_called_once_with(
            "https://api.frankfurter.dev/v2/rate/USD/AED", params=None, timeout=5
        )

    def test_get_rate_accepts_integer_rates(self):
        self.respond(text=rate_json("KWD", "IRR", "6344001"))
        self.assertEqual(self.client.get_rate("KWD", "IRR").rate, Decimal("6344001"))

    def test_get_currencies_keeps_only_fiat_currencies(self):
        self.respond(
            text="""[
              {"iso_code": "USD", "name": "United States Dollar", "symbol": "$", "type": "currency"},
              {"iso_code": "BTC", "name": "Bitcoin", "symbol": "B", "type": "crypto"},
              {"iso_code": "XAU", "name": "Gold", "symbol": "XAU", "type": "metal"}
            ]"""
        )

        currencies = self.client.get_currencies()

        self.assertEqual([c.code for c in currencies], ["USD"])
        self.assertEqual(currencies[0].name, "United States Dollar")

    def test_get_time_series_sends_query_parameters(self):
        self.respond(text="[" + rate_json("EUR", "USD", "1.0823", "2026-12-05") + "]")

        points = self.client.get_time_series("EUR", ["USD", "GBP"], date(2026, 11, 5))

        self.assertEqual(len(points), 1)
        self.assertEqual(
            self.session.get.call_args.kwargs["params"],
            {"base": "EUR", "quotes": "USD,GBP", "from": "2026-11-05"},
        )

    def test_empty_time_series_is_returned_as_empty_list(self):
        self.respond(text="[]")
        self.assertEqual(self.client.get_time_series("EUR", ["USD"], date(2030, 1, 1)), [])

    # -- network failures --------------------------------------------------

    def test_timeout(self):
        self.session.get.side_effect = requests.Timeout("read timed out")
        with self.assertRaises(UpstreamTimeout), self.assertLogs("apps.converter.frankfurter", "WARNING"):
            self.client.get_rate("USD", "AED")

    def test_connection_error(self):
        self.session.get.side_effect = requests.ConnectionError("DNS lookup failed")
        with self.assertRaises(UpstreamUnavailable), self.assertLogs("apps.converter.frankfurter", "WARNING"):
            self.client.get_rate("USD", "AED")

    # -- HTTP errors -------------------------------------------------------

    def test_server_errors_and_rate_limiting_mean_unavailable(self):
        for status_code in (500, 502, 503, 429):
            with self.subTest(status=status_code):
                self.respond(status_code, "oops")
                with self.assertRaises(UpstreamUnavailable), self.assertLogs("apps.converter.frankfurter"):
                    self.client.get_rate("USD", "AED")

    def test_invalid_currency_means_rate_not_available(self):
        self.respond(422, '{"status": 422, "message": "invalid currency: XXX"}')
        with self.assertRaises(RateNotAvailable), self.assertLogs("apps.converter.frankfurter", "INFO"):
            self.client.get_rate("USD", "XXX")

    def test_404_on_currency_list_is_a_bad_response_not_a_missing_rate(self):
        self.respond(404, '{"status": 404, "message": "not found"}')
        with self.assertRaises(UpstreamBadResponse), self.assertLogs("apps.converter.frankfurter"):
            self.client.get_currencies()

    # -- bad payloads ------------------------------------------------------

    def test_bad_payloads_are_rejected(self):
        cases = {
            "empty body": "",
            "whitespace body": "   ",
            "not JSON": "<html>Maintenance</html>",
            "missing rate": '{"date": "2026-12-04", "base": "USD", "quote": "AED"}',
            "rate is a string": '{"date": "2026-12-04", "base": "USD", "quote": "AED", "rate": "3.67"}',
            "rate is null": '{"date": "2026-12-04", "base": "USD", "quote": "AED", "rate": null}',
            "rate is zero": rate_json("USD", "AED", "0"),
            "rate is negative": rate_json("USD", "AED", "-3.67"),
            "rate is NaN": '{"date": "2026-12-04", "base": "USD", "quote": "AED", "rate": NaN}',
            "bad date": '{"date": "yesterday", "base": "USD", "quote": "AED", "rate": 3.67}',
            "wrong pair": rate_json("USD", "EUR", "0.92"),
            "list instead of object": "[]",
        }
        for name, body in cases.items():
            with self.subTest(name):
                self.respond(text=body)
                with self.assertRaises(UpstreamBadResponse), self.assertLogs("apps.converter.frankfurter", "ERROR"):
                    self.client.get_rate("USD", "AED")

    def test_empty_currency_list_is_rejected(self):
        self.respond(text="[]")
        with self.assertRaises(UpstreamBadResponse), self.assertLogs("apps.converter.frankfurter", "ERROR"):
            self.client.get_currencies()
