"""Service-layer tests: real PostgreSQL test database, fake Frankfurter client."""

from datetime import date, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from apps.converter import services
from apps.converter.frankfurter import CurrencyInfo, RateNotAvailable, UpstreamUnavailable
from apps.converter.models import ConversionHistory, Currency, ExchangeRateCache

from .helpers import StubClient, create_currencies


class ExchangeRateServiceTests(TestCase):
    def test_first_call_fetches_and_stores_the_rate(self):
        client = StubClient(rate="3.6725")

        quote = services.get_exchange_rate("USD", "AED", client=client)

        self.assertEqual(quote.exchange_rate, Decimal("3.6725"))
        self.assertEqual(quote.rate_date, date(2026, 12, 4))
        self.assertFalse(quote.cached)
        self.assertEqual(ExchangeRateCache.objects.get().exchange_rate, Decimal("3.6725"))

    def test_second_call_within_ttl_uses_the_cache(self):
        client = StubClient()
        services.get_exchange_rate("USD", "AED", client=client)

        quote = services.get_exchange_rate("USD", "AED", client=client)

        self.assertTrue(quote.cached)
        self.assertEqual(len(client.calls), 1)

    def test_expired_cache_entry_is_refreshed(self):
        services.get_exchange_rate("USD", "AED", client=StubClient(rate="3.60"))
        ExchangeRateCache.objects.update(fetched_at=timezone.now() - timedelta(hours=2))

        quote = services.get_exchange_rate("USD", "AED", client=StubClient(rate="3.70"))

        self.assertEqual(quote.exchange_rate, Decimal("3.70"))
        self.assertEqual(ExchangeRateCache.objects.count(), 1)  # updated, not duplicated


class ConvertCurrencyTests(TestCase):
    def test_saves_history_using_exactly_the_stored_rate(self):
        record = services.convert_currency("USD", "AED", Decimal("100"), client=StubClient(rate="3.6725"))

        record.refresh_from_db()
        self.assertEqual(record.converted_amount, Decimal("367.25"))
        self.assertEqual(record.exchange_rate, Decimal("3.6725"))
        self.assertEqual(record.amount * record.exchange_rate, Decimal("367.25"))
        self.assertEqual(ConversionHistory.objects.count(), 1)

    def test_nothing_is_saved_when_the_provider_fails(self):
        class FailingClient(StubClient):
            def get_rate(self, base, quote):
                raise UpstreamUnavailable()

        with self.assertRaises(UpstreamUnavailable):
            services.convert_currency("USD", "AED", Decimal("100"), client=FailingClient())
        self.assertEqual(ConversionHistory.objects.count(), 0)


class CurrencySyncTests(TestCase):
    def upstream(self, *codes):
        return StubClient(currencies=[CurrencyInfo(code=c, name=f"{c} name", symbol="") for c in codes])

    def sync(self, client, sync_function=services.sync_currencies):
        """Run a sync and check that it logs a summary line."""
        with self.assertLogs("apps.converter.services", "INFO") as logs:
            result = sync_function(client)
        self.assertIn("Synced", logs.output[-1])
        return result

    def test_creates_currencies(self):
        result = self.sync(self.upstream("USD", "EUR"))

        self.assertEqual(result.total, 2)
        self.assertEqual(sorted(Currency.objects.values_list("currency_code", flat=True)), ["EUR", "USD"])

    def test_updates_names_and_keeps_created_at(self):
        create_currencies("USD")
        created_at = Currency.objects.get().created_at

        self.sync(self.upstream("USD"))

        usd = Currency.objects.get()
        self.assertEqual(usd.currency_name, "USD name")
        self.assertEqual(usd.created_at, created_at)

    def test_deactivates_currencies_no_longer_listed(self):
        create_currencies("USD", "EUR")

        result = self.sync(self.upstream("USD"))

        self.assertEqual(result.deactivated, 1)
        self.assertFalse(Currency.objects.get(currency_code="EUR").is_active)

    def test_keeps_admin_deactivation_of_listed_currency(self):
        create_currencies("USD", "EUR")
        Currency.objects.filter(currency_code="EUR").update(is_active=False)

        self.sync(self.upstream("USD", "EUR"))

        self.assertFalse(Currency.objects.get(currency_code="EUR").is_active)

    def test_ensure_loaded_syncs_an_empty_table(self):
        self.sync(self.upstream("USD"), services.ensure_currencies_loaded)
        self.assertEqual(Currency.objects.count(), 1)

    def test_ensure_loaded_does_nothing_when_fresh(self):
        create_currencies("USD")
        client = self.upstream("USD", "EUR")
        services.ensure_currencies_loaded(client)
        self.assertEqual(client.calls, [])

    def test_stale_list_is_kept_when_refresh_fails(self):
        create_currencies("USD")
        Currency.objects.update(updated_at=timezone.now() - timedelta(days=2))

        class FailingClient(StubClient):
            def get_currencies(self):
                raise UpstreamUnavailable()

        with self.assertLogs("apps.converter.services", "WARNING"):
            services.ensure_currencies_loaded(FailingClient())
        self.assertEqual(Currency.objects.count(), 1)


class MarketDataTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_rate_history_summary(self):
        client = StubClient(
            series={("EUR", "USD"): [("2026-12-01", "1.10"), ("2026-12-02", "1.12"), ("2026-12-03", "1.089")]}
        )

        history = services.get_rate_history("EUR", "USD", 30, client=client)

        self.assertEqual([p.rate for p in history.points], [Decimal("1.10"), Decimal("1.12"), Decimal("1.089")])
        self.assertEqual(history.high, Decimal("1.12"))
        self.assertEqual(history.low, Decimal("1.089"))
        self.assertEqual(history.change_percent, Decimal("-1.00"))

    def test_rate_history_is_cached(self):
        client = StubClient(series={("EUR", "USD"): [("2026-12-01", "1.10")]})
        services.get_rate_history("EUR", "USD", 30, client=client)
        services.get_rate_history("EUR", "USD", 30, client=client)
        self.assertEqual(len(client.calls), 1)

    def test_empty_rate_history_raises(self):
        with self.assertRaises(RateNotAvailable):
            services.get_rate_history("EUR", "USD", 30, client=StubClient())

    def test_major_pairs_board(self):
        series = {
            pair: [("2026-12-04", "1.0000"), ("2026-12-05", "1.0100")] for pair in services.MAJOR_PAIRS
        }
        client = StubClient(series=series)

        board = services.get_major_pairs(client=client)

        self.assertEqual([p.pair for p in board], [f"{b}/{q}" for b, q in services.MAJOR_PAIRS])
        self.assertEqual(board[0].rate, Decimal("1.0100"))
        self.assertEqual(board[0].previous_rate, Decimal("1.0000"))
        self.assertEqual(board[0].change_percent, Decimal("1.00"))
        # One request per base currency (EUR, GBP, USD, AUD, NZD), not per pair.
        self.assertEqual(len(client.calls), 5)
