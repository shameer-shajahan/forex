"""Model validation and PostgreSQL CHECK / UNIQUE constraints."""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.converter.models import ConversionHistory, Currency, ExchangeRateCache


def history(**overrides):
    values = {
        "from_currency": "USD",
        "to_currency": "AED",
        "amount": Decimal("100.00"),
        "exchange_rate": Decimal("3.6725"),
        "converted_amount": Decimal("367.25"),
        "rate_date": date(2026, 12, 4),
    }
    values.update(overrides)
    return ConversionHistory(**values)


class ConversionHistoryConstraintTests(TestCase):
    def assert_rejected_by_database(self, record):
        # save() skips model validation, so this proves PostgreSQL itself refuses the row.
        with self.assertRaises(IntegrityError), transaction.atomic():
            record.save()

    def test_valid_record_saves(self):
        history().save()
        self.assertEqual(ConversionHistory.objects.count(), 1)

    def test_database_rejects_invalid_rows(self):
        cases = {
            "zero amount": {"amount": Decimal("0")},
            "negative amount": {"amount": Decimal("-1")},
            "zero rate": {"exchange_rate": Decimal("0")},
            "negative converted amount": {"converted_amount": Decimal("-1")},
            "same currency": {"to_currency": "USD"},
        }
        for name, overrides in cases.items():
            with self.subTest(name):
                self.assert_rejected_by_database(history(**overrides))

    def test_model_validation_explains_same_currency_error(self):
        with self.assertRaises(ValidationError) as ctx:
            history(to_currency="USD").full_clean()
        self.assertIn("to_currency", ctx.exception.message_dict)

    def test_model_validation_rejects_lowercase_codes(self):
        with self.assertRaises(ValidationError) as ctx:
            history(from_currency="usd").full_clean()
        self.assertIn("from_currency", ctx.exception.message_dict)


class OtherConstraintTests(TestCase):
    def test_currency_code_must_be_unique(self):
        Currency.objects.create(currency_code="USD", currency_name="US Dollar")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Currency.objects.create(currency_code="USD", currency_name="Duplicate")

    def test_currency_code_format_is_checked_by_database(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Currency.objects.create(currency_code="usd", currency_name="lower case")

    def test_one_cached_rate_per_pair(self):
        values = {"exchange_rate": Decimal("3.67"), "rate_date": date(2026, 12, 4), "fetched_at": timezone.now()}
        ExchangeRateCache.objects.create(base_currency="USD", target_currency="AED", **values)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ExchangeRateCache.objects.create(base_currency="USD", target_currency="AED", **values)
