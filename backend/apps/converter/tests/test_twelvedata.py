"""
Tests for the Twelve Data provider: the HTTP client on its own, and the API
end to end with Twelve Data as the provider. No network: a fake server
answers every request, and counts what was asked for (each pair = 1 credit).
"""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import mock

import requests
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.converter import money
from apps.converter.frankfurter import FrankfurterClient
from apps.converter.models import ConversionHistory, Currency
from apps.converter.rate_provider import (
    CurrencyInfo,
    RateNotAvailable,
    UpstreamBadResponse,
    UpstreamDailyLimit,
    UpstreamRateLimited,
    UpstreamTimeout,
    UpstreamUnavailable,
    get_rate_client,
)
from apps.converter.services import sync_currencies
from apps.converter.twelvedata import MAX_OUTPUT_SIZE, TwelveDataClient, seconds_until_next_minute

from .helpers import StubClient, create_currencies, fake_response

BASE_URL = "https://api.twelvedata.test"
RATE_TIMESTAMP = int(datetime(2026, 12, 4, 15, 30, tzinfo=UTC).timestamp())

NAMES = {
    "USD": "US Dollar", "EUR": "Euro", "GBP": "British Pound", "JPY": "Japanese Yen",
    "CHF": "Swiss Franc", "AUD": "Australian Dollar", "CAD": "Canadian Dollar",
    "NZD": "New Zealand Dollar", "AED": "UAE Dirham", "INR": "Indian Rupee",
}
MAJORS = ["EUR/USD", "GBP/USD", "USD/JPY", "USD/CHF", "AUD/USD", "USD/CAD", "NZD/USD"]
# Two daily closes per listed symbol: yesterday and today.
CLOSES = {
    "USD/AED": ["3.6725", "3.6730"],
    "AED/INR": ["22.50", "22.60"],
    "USD/INR": ["84.00", "84.50"],
    "USD/JPY": ["150.00", "151.00"],
}


def json_response(status_code, body):
    return fake_response(status_code, json.dumps(body))


def error_body(code, message="**symbol** not found"):
    return {"code": code, "message": message, "status": "error"}


class FakeTwelveData:
    """Routes fake HTTP calls by path, like a tiny Twelve Data server."""

    def __init__(self):
        self.listed = set(MAJORS) | {"USD/AED", "AED/INR", "USD/INR", "BTC/USDT"}
        self.rates = {"USD/AED": 3.6725, "EUR/USD": 1.0823, "INR/AED": 0.04394}
        self.symbol_errors = {}  # symbol -> error code returned inside a batch
        self.calls = []  # (path, symbol parameter)

    def symbols_requested(self, path="/time_series"):
        return [symbol for p, value in self.calls if p == path for symbol in value.split(",")]

    def __call__(self, url, params=None, timeout=None):
        path = url.removeprefix(BASE_URL)
        params = params or {}
        self.calls.append((path, params.get("symbol", "")))

        if path == "/exchange_rate":
            symbol = params["symbol"]
            if symbol in self.symbol_errors:
                code = self.symbol_errors[symbol]
                return json_response(code, error_body(code, "limit reached"))
            if symbol not in self.rates:
                return json_response(400, error_body(400))
            return json_response(200, {"symbol": symbol, "rate": self.rates[symbol], "timestamp": RATE_TIMESTAMP})

        if path == "/time_series":
            symbols = params["symbol"].split(",")
            entries = {symbol: self.series_entry(symbol) for symbol in symbols}
            if len(symbols) == 1:
                entry = entries[symbols[0]]
                return json_response(entry.get("code", 200), entry)
            return json_response(200, entries)

        if path == "/forex_pairs":
            data = [
                {
                    "symbol": symbol,
                    "currency_group": "Major",
                    "currency_base": NAMES.get(symbol.split("/")[0], "Bitcoin"),
                    "currency_quote": NAMES.get(symbol.split("/")[1], "Tether"),
                }
                for symbol in sorted(self.listed)
            ]
            return json_response(200, {"data": data, "status": "ok"})

        return json_response(404, error_body(404, "not found"))

    def series_entry(self, symbol):
        if symbol in self.symbol_errors:
            return error_body(self.symbol_errors[symbol], "limit reached")
        if symbol not in self.listed:
            return error_body(404)
        today = timezone.now().date()
        closes = CLOSES.get(symbol, ["1.0000", "1.0100"])
        return {
            "meta": {"symbol": symbol, "interval": "1day"},
            "values": [
                {"datetime": (today - timedelta(days=1)).isoformat(), "close": closes[0]},
                {"datetime": today.isoformat(), "close": closes[1]},
            ],
            "status": "ok",
        }


class TwelveDataClientTests(SimpleTestCase):
    def setUp(self):
        cache.clear()  # the pair list is cached
        self.server = FakeTwelveData()
        self.session = mock.MagicMock()
        self.session.headers = {}
        self.session.get.side_effect = self.server
        self.client = TwelveDataClient(api_key="test-key", base_url=BASE_URL, timeout=5, session=self.session)
        self.today = timezone.now().date()
        self.start = self.today - timedelta(days=30)

    def respond(self, status_code, text):
        self.session.get.side_effect = None
        self.session.get.return_value = fake_response(status_code, text)

    # -- latest rate -----------------------------------------------------------

    def test_api_key_is_sent_in_a_header_not_the_url(self):
        self.client.get_rate("USD", "AED")

        self.assertEqual(self.session.headers["Authorization"], "apikey test-key")
        for call in self.session.get.call_args_list:
            self.assertNotIn("test-key", repr(call))

    def test_get_rate_parses_exact_decimal_and_utc_date(self):
        point = self.client.get_rate("USD", "AED")

        self.assertIsInstance(point.rate, Decimal)
        self.assertEqual(point.rate, Decimal("3.6725"))
        self.assertEqual(point.date, datetime(2026, 12, 4).date())
        self.assertEqual((point.base, point.quote), ("USD", "AED"))

    def test_get_rate_unknown_pair(self):
        with self.assertLogs("apps.converter.twelvedata", "INFO"), self.assertRaises(RateNotAvailable):
            self.client.get_rate("USD", "XYZ")

    def test_errors_map_to_application_errors(self):
        rate_limited = json.dumps(error_body(429, "You have run out of API credits for the current minute"))
        cases = [
            (429, rate_limited, UpstreamRateLimited),
            (200, rate_limited, UpstreamRateLimited),  # error body with HTTP 200
            (401, json.dumps(error_body(401, "**apikey** parameter is incorrect")), UpstreamUnavailable),
            (500, "Internal Server Error", UpstreamUnavailable),
            (200, "<html>maintenance</html>", UpstreamBadResponse),
            (200, "", UpstreamBadResponse),
            (200, '{"symbol": "EUR/GBP", "rate": 0.85, "timestamp": 1796400000}', UpstreamBadResponse),
            (200, '{"symbol": "USD/AED", "rate": "abc", "timestamp": 1796400000}', UpstreamBadResponse),
            (200, '{"symbol": "USD/AED", "rate": -1.5, "timestamp": 1796400000}', UpstreamBadResponse),
            (200, '{"symbol": "USD/AED", "rate": null, "timestamp": 1796400000}', UpstreamBadResponse),
            (200, '{"symbol": "USD/AED", "rate": 3.67}', UpstreamBadResponse),
        ]
        for status_code, text, error in cases:
            with self.subTest(status=status_code, body=text[:40]):
                self.respond(status_code, text)
                with self.assertLogs("apps.converter.twelvedata"), self.assertRaises(error):
                    self.client.get_rate("USD", "AED")

    def test_minute_limit_says_when_to_retry(self):
        self.respond(429, json.dumps(error_body(429, "You have run out of API credits for the current minute.")))

        with self.assertLogs("apps.converter.twelvedata", "WARNING"), self.assertRaises(UpstreamRateLimited) as caught:
            self.client.get_rate("USD", "AED")

        self.assertIn(caught.exception.details["retry_after"], range(2, 62))

    def test_daily_limit_is_not_a_one_minute_wait(self):
        self.respond(429, json.dumps(error_body(429, "You have run out of API credits for the day.")))

        with self.assertLogs("apps.converter.twelvedata", "WARNING"), self.assertRaises(UpstreamDailyLimit) as caught:
            self.client.get_rate("USD", "AED")

        self.assertNotIn("retry_after", caught.exception.details)
        self.assertIn("tomorrow", caught.exception.message)

    def test_seconds_until_next_minute(self):
        for second, expected in [(0, 61), (30, 31), (59, 2)]:
            now = datetime(2026, 12, 5, 17, 14, second, tzinfo=UTC)
            self.assertEqual(seconds_until_next_minute(now), expected)

    def test_network_errors(self):
        for exc, error in [
            (requests.Timeout("read timed out"), UpstreamTimeout),
            (requests.ConnectionError("Name or service not known"), UpstreamUnavailable),
        ]:
            with self.subTest(error=error.__name__):
                self.session.get.side_effect = exc
                with self.assertLogs("apps.converter.twelvedata"), self.assertRaises(error):
                    self.client.get_rate("USD", "AED")

    # -- history ---------------------------------------------------------------

    def test_listed_pairs_come_in_one_batch_request(self):
        points = self.client.get_time_series("USD", ["JPY", "CHF", "CAD"], self.start)

        self.assertEqual(len(self.session.get.call_args_list), 1)
        params = self.session.get.call_args.kwargs["params"]
        self.assertEqual(params["symbol"], "USD/JPY,USD/CHF,USD/CAD")
        self.assertEqual(params["interval"], "1day")
        self.assertEqual(params["start_date"], self.start.isoformat())
        self.assertEqual(params["outputsize"], MAX_OUTPUT_SIZE)
        self.assertNotIn("end_date", params)
        self.assertEqual(len(points), 6)
        jpy = sorted((p for p in points if p.quote == "JPY"), key=lambda p: p.date)
        self.assertEqual([p.rate for p in jpy], [Decimal("150.00"), Decimal("151.00")])
        self.assertTrue(all(p.base == "USD" for p in points))

    def test_end_date_is_inclusive(self):
        yesterday = self.today - timedelta(days=1)

        points = self.client.get_time_series("EUR", ["USD"], self.start, end=yesterday)

        # Twelve Data's end_date is exclusive, so the client asks for one day more...
        self.assertEqual(self.session.get.call_args.kwargs["params"]["end_date"], self.today.isoformat())
        # ...and never returns anything after `end`.
        self.assertEqual([p.date for p in points], [yesterday])

    def test_unlisted_pair_is_built_from_its_inverse(self):
        with self.assertLogs("apps.converter.twelvedata", "INFO"):
            points = self.client.get_time_series("INR", ["AED"], self.start)

        self.assertEqual(
            self.server.calls,
            [("/time_series", "INR/AED"), ("/forex_pairs", ""), ("/time_series", "AED/INR")],
        )
        self.assertEqual(
            [p.rate for p in sorted(points, key=lambda p: p.date)],
            [money.invert_rate(Decimal("22.50")), money.invert_rate(Decimal("22.60"))],
        )
        self.assertTrue(all((p.base, p.quote) == ("INR", "AED") for p in points))

    def test_unlisted_pair_is_built_from_a_usd_cross(self):
        with self.assertLogs("apps.converter.twelvedata", "INFO"):
            points = self.client.get_time_series("INR", ["JPY"], self.start)

        # INR/JPY = (1 / USD/INR) x USD/JPY, both legs in one request.
        self.assertEqual(self.server.calls[-1], ("/time_series", "USD/INR,USD/JPY"))
        latest = max(points, key=lambda p: p.date)
        expected = (Decimal("151.00") / Decimal("84.50")).quantize(money.RATE_QUANTUM)
        self.assertEqual(latest.rate, expected)

    def test_pair_with_no_route_has_no_points(self):
        with self.assertLogs("apps.converter.twelvedata", "INFO"):
            # SEK is in no listed pair, so neither an inverse nor a USD cross exists.
            points = self.client.get_time_series("AED", ["SEK"], self.start)

        self.assertEqual(points, [])
        self.assertEqual(self.server.calls, [("/time_series", "AED/SEK"), ("/forex_pairs", "")])

    def test_pair_list_is_fetched_once(self):
        with self.assertLogs("apps.converter.twelvedata", "INFO"):
            self.client.get_time_series("INR", ["AED"], self.start)
            self.client.get_time_series("INR", ["JPY"], self.start)
            self.client.get_currencies()

        self.assertEqual(self.server.symbols_requested("/forex_pairs").count(""), 1)

    def test_unknown_symbol_in_a_batch_is_skipped(self):
        with self.assertLogs("apps.converter.twelvedata", "INFO"):
            points = self.client.get_time_series("USD", ["JPY", "XYZ"], self.start)

        self.assertEqual({p.quote for p in points}, {"JPY"})

    def test_rate_limit_inside_a_batch(self):
        self.server.symbol_errors["USD/CHF"] = 429

        with self.assertLogs("apps.converter.twelvedata"), self.assertRaises(UpstreamRateLimited):
            self.client.get_time_series("USD", ["JPY", "CHF"], self.start)

    def test_malformed_series(self):
        bad_values = [
            '{"values": "nope", "status": "ok"}',
            '{"values": [{"datetime": "yesterday", "close": "1.1"}], "status": "ok"}',
            '{"values": [{"datetime": "2026-12-04", "close": "0"}], "status": "ok"}',
            '{"values": [{"datetime": "2026-12-04"}], "status": "ok"}',
        ]
        for text in bad_values:
            with self.subTest(body=text):
                self.respond(200, text)
                with self.assertLogs("apps.converter.twelvedata"), self.assertRaises(UpstreamBadResponse):
                    self.client.get_time_series("EUR", ["USD"], datetime(2026, 12, 1).date())

    # -- currencies ------------------------------------------------------------

    def test_get_currencies_from_the_pair_list(self):
        currencies = self.client.get_currencies()

        codes = [c.code for c in currencies]
        self.assertEqual(codes, sorted(codes))
        # Symbols come from the bundled list (Twelve Data sends none).
        self.assertIn(CurrencyInfo(code="AED", name="UAE Dirham", symbol="د.إ"), currencies)
        self.assertIn(CurrencyInfo(code="USD", name="US Dollar", symbol="$"), currencies)
        self.assertNotIn("USDT", codes)  # BTC/USDT is not a pair of ISO currency codes
        self.assertNotIn("BTC", codes)


class ProviderChoiceTests(SimpleTestCase):
    def test_setting_chooses_the_client(self):
        with override_settings(FX_PROVIDER="frankfurter"):
            self.assertIsInstance(get_rate_client(), FrankfurterClient)
        with override_settings(FX_PROVIDER="twelvedata", TWELVEDATA_API_KEY="test-key"):
            self.assertIsInstance(get_rate_client(), TwelveDataClient)


class SyncKeepsSymbolsTests(TestCase):
    def test_stored_symbols_survive_a_provider_without_symbols(self):
        Currency.objects.create(currency_code="USD", currency_name="United States Dollar", symbol="$")
        client = StubClient(
            currencies=[CurrencyInfo("USD", "US Dollar", ""), CurrencyInfo("EUR", "Euro", "")]
        )

        with self.assertLogs("apps.converter.services", "INFO"):
            sync_currencies(client)

        usd = Currency.objects.get(currency_code="USD")
        self.assertEqual((usd.currency_name, usd.symbol), ("US Dollar", "$"))
        self.assertEqual(Currency.objects.get(currency_code="EUR").symbol, "")


@override_settings(FX_PROVIDER="twelvedata", TWELVEDATA_API_KEY="test-key", TWELVEDATA_BASE_URL=BASE_URL)
class TwelveDataApiTests(APITestCase):
    """The REST API with Twelve Data as the provider; only the network is faked."""

    def setUp(self):
        cache.clear()
        create_currencies("USD", "AED", "EUR", "GBP", "JPY", "INR")
        self.server = FakeTwelveData()
        patcher = mock.patch("requests.Session.get", side_effect=self.server)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_rate_lookup(self):
        response = self.client.get("/api/rates/", {"from": "USD", "to": "AED"})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["exchange_rate"], "3.6725")
        self.assertEqual(body["inverse_rate"], "0.2722940776038121")
        self.assertEqual(body["rate_date"], "2026-12-04")

    def test_convert(self):
        response = self.client.post(
            "/api/convert/", {"from_currency": "USD", "to_currency": "AED", "amount": "100"}, format="json"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["converted_amount"], "367.25")
        self.assertEqual(ConversionHistory.objects.count(), 1)

    def test_rate_history_for_an_unlisted_pair(self):
        with self.assertLogs("apps.converter.twelvedata", "INFO"):
            response = self.client.get("/api/rates/history/", {"from": "INR", "to": "AED", "days": 30})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["points"]), 2)

    def test_major_pairs_cost_one_credit_per_pair(self):
        response = self.client.get("/api/market/majors/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["pair"] for row in response.json()], MAJORS)
        # 7 pairs, 7 credits: no pair list, no retries.
        self.assertEqual(sorted(self.server.symbols_requested()), sorted(MAJORS))
        self.assertEqual(self.server.symbols_requested("/forex_pairs"), [])

        self.client.get("/api/market/majors/")
        self.assertEqual(len(self.server.symbols_requested()), 7)  # second load: from the cache

    def test_running_out_of_credits(self):
        self.server.symbol_errors["USD/AED"] = 429

        with self.assertLogs("apps.converter.twelvedata", "WARNING"), self.assertLogs("django.request", "ERROR"):
            response = self.client.get("/api/rates/", {"from": "USD", "to": "AED"})

        self.assertEqual(response.status_code, 503)
        error = response.json()["error"]
        self.assertEqual(error["code"], "upstream_rate_limited")
        self.assertIn("try again in a minute", error["message"])
        # The React app reads details.retry_after; other clients get the header.
        self.assertEqual(response["Retry-After"], str(error["details"]["retry_after"]))
