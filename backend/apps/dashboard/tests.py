"""Tests for GET /api/dashboard/."""

from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.converter.models import ConversionHistory, Currency, ExchangeRateCache


def record(from_currency, to_currency, created_at=None):
    row = ConversionHistory.objects.create(
        from_currency=from_currency,
        to_currency=to_currency,
        amount=Decimal("10"),
        exchange_rate=Decimal("2"),
        converted_amount=Decimal("20"),
        amount_given=Decimal("20"),
        rate_date=date(2026, 12, 4),
    )
    if created_at:
        ConversionHistory.objects.filter(pk=row.pk).update(created_at=created_at)
    return row


class DashboardTests(APITestCase):
    def test_empty_database(self):
        response = self.client.get("/api/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_conversions"], 0)
        self.assertEqual(response.json()["top_currencies"], [])
        self.assertEqual(response.json()["recent_conversions"], [])

    def test_statistics(self):
        Currency.objects.create(currency_code="USD", currency_name="United States Dollar")
        record("USD", "AED")
        record("USD", "AED")
        record("EUR", "USD")
        record("GBP", "EUR", created_at=timezone.now() - timedelta(days=3))
        ExchangeRateCache.objects.create(
            base_currency="USD",
            target_currency="AED",
            exchange_rate=Decimal("3.6725"),
            rate_date=date(2026, 12, 4),
            fetched_at=timezone.now(),
        )

        # The dashboard reads only our database: it must never call Frankfurter.
        with mock.patch("apps.converter.frankfurter.requests.Session.get") as http_get:
            body = self.client.get("/api/dashboard/").json()
        http_get.assert_not_called()

        self.assertEqual(body["total_conversions"], 4)
        self.assertEqual(body["conversions_today"], 3)
        self.assertEqual(body["unique_pairs"], 3)
        self.assertEqual(
            body["top_currencies"][0],
            {"currency_code": "USD", "currency_name": "United States Dollar", "count": 3},
        )
        self.assertEqual(body["top_pairs"][0]["from_currency"], "USD")
        self.assertEqual(body["top_pairs"][0]["count"], 2)
        self.assertEqual(len(body["recent_conversions"]), 4)
        self.assertEqual(body["latest_rates"][0]["exchange_rate"], "3.6725")

    def test_weekday_activity_covers_the_last_four_weeks(self):
        now = timezone.now()
        two_days_ago = now - timedelta(days=2)
        record("USD", "AED", created_at=now)
        record("USD", "AED", created_at=now)
        record("EUR", "USD", created_at=two_days_ago)
        record("EUR", "USD", created_at=now - timedelta(weeks=5))  # too old: excluded

        body = self.client.get("/api/dashboard/").json()

        activity = body["weekday_activity"]
        self.assertEqual([day["label"] for day in activity], ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
        counts = {day["weekday"]: day["count"] for day in activity}
        self.assertEqual(counts[now.isoweekday()], 2)
        self.assertEqual(counts[two_days_ago.isoweekday()], 1)
        self.assertEqual(sum(counts.values()), 3)
        self.assertEqual(body["activity_weeks"], 4)
