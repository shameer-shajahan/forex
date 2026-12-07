"""
Serializers: validate incoming data and shape outgoing JSON.

Input serializers check *everything* about a request before any service runs,
so services can trust their arguments. Output decimals are sent as strings.
"""

import re
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import serializers

from . import money, services
from .models import ConversionHistory, Currency, OfficeSettings


def rate_field(**kwargs):
    """Exchange rate as a string without trailing zeros: "3.6725", not "3.6725000000000000"."""
    return serializers.DecimalField(
        max_digits=money.RATE_MAX_DIGITS,
        decimal_places=money.RATE_DECIMAL_PLACES,
        normalize_output=True,
        read_only=True,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------


class CurrencyCodeField(serializers.CharField):
    """Accepts " usd " and returns "USD"; rejects anything that is not 3 letters."""

    def __init__(self, **kwargs):
        kwargs.setdefault("max_length", 10)
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        code = super().to_internal_value(data).strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", code):
            raise serializers.ValidationError("Enter a 3-letter currency code, e.g. USD.")
        return code


class CurrencyPairSerializer(serializers.Serializer):
    """A valid, supported pair of two different currencies."""

    from_currency = CurrencyCodeField()
    to_currency = CurrencyCodeField()

    def validate(self, attrs):
        if attrs["from_currency"] == attrs["to_currency"]:
            raise serializers.ValidationError(
                {"to_currency": "Source and target currencies must be different."}
            )
        supported = services.get_supported_codes()
        errors = {
            field: f"'{attrs[field]}' is not a supported currency."
            for field in ("from_currency", "to_currency")
            if attrs[field] not in supported
        }
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class ConvertRequestSerializer(CurrencyPairSerializer):
    amount = serializers.DecimalField(
        max_digits=money.AMOUNT_MAX_DIGITS,
        decimal_places=money.AMOUNT_DECIMAL_PLACES,
        min_value=money.MIN_AMOUNT,
        max_value=money.MAX_AMOUNT,
        error_messages={
            "min_value": "Amount must be at least 0.01.",
            "max_value": "Amount cannot exceed 1,000,000,000.",
            "max_decimal_places": "Amount can have at most 2 decimal places.",
        },
    )


class RateHistoryQuerySerializer(CurrencyPairSerializer):
    days = serializers.IntegerField(min_value=7, max_value=365, default=30)


class HistoryQuerySerializer(serializers.Serializer):
    """
    Filters for GET /api/history/. Currency filters are lenient (an unknown
    code just matches nothing); dates and the time zone must be valid.
    """

    EARLIEST = date(2000, 1, 1)
    LATEST = date(2100, 12, 31)

    from_currency = serializers.CharField(required=False, allow_blank=True, max_length=10)
    to_currency = serializers.CharField(required=False, allow_blank=True, max_length=10)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    tz = serializers.CharField(required=False, max_length=64)

    def validate_from_currency(self, value):
        return value.strip().upper()

    def validate_to_currency(self, value):
        return value.strip().upper()

    def _check_range(self, value):
        if not self.EARLIEST <= value <= self.LATEST:
            raise serializers.ValidationError("Choose a date between 2000 and 2100.")
        return value

    validate_date_from = _check_range
    validate_date_to = _check_range

    def validate_tz(self, value):
        try:
            return ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise serializers.ValidationError("Unknown time zone. Use a name such as Asia/Kolkata.") from exc

    def validate(self, attrs):
        if attrs.get("date_from") and attrs.get("date_to") and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": "The end date must be on or after the start date."})
        return attrs


class OfficeSettingsSerializer(serializers.ModelSerializer):
    TOO_HIGH = "The margin cannot be more than 50%."

    margin_percent = serializers.DecimalField(
        max_digits=money.MARGIN_MAX_DIGITS,
        decimal_places=money.MARGIN_DECIMAL_PLACES,
        error_messages={
            "max_digits": TOO_HIGH,
            "max_whole_digits": TOO_HIGH,
            "max_decimal_places": "The margin can have at most 2 decimal places.",
            "invalid": "Enter the margin as a number, e.g. 1.5",
        },
    )

    class Meta:
        model = OfficeSettings
        fields = ["margin_percent", "updated_at"]
        read_only_fields = ["updated_at"]

    def validate_margin_percent(self, value):
        # Checked here rather than with min_value/max_value: those messages
        # are %-formatted by Django, which breaks on the "%" sign.
        if value < 0:
            raise serializers.ValidationError("The margin cannot be negative.")
        if value > money.MAX_MARGIN_PERCENT:
            raise serializers.ValidationError(self.TOO_HIGH)
        return value


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


class CurrencySerializer(serializers.ModelSerializer):
    class Meta:
        model = Currency
        fields = ["currency_code", "currency_name", "symbol"]


def money_field(**kwargs):
    """A money amount as a string with 2 decimals; no digit limit (totals can be large)."""
    return serializers.DecimalField(max_digits=None, decimal_places=money.AMOUNT_DECIMAL_PLACES, read_only=True, **kwargs)


class ConversionHistorySerializer(serializers.ModelSerializer):
    exchange_rate = rate_field()
    inverse_rate = rate_field()
    office_rate = rate_field()
    profit = money_field()

    class Meta:
        model = ConversionHistory
        fields = [
            "id",
            "from_currency",
            "to_currency",
            "amount",
            "exchange_rate",
            "inverse_rate",
            "converted_amount",
            "margin_percent",
            "office_rate",
            "amount_given",
            "profit",
            "rate_date",
            "created_at",
        ]
        read_only_fields = fields


class CurrencyTotalsSerializer(serializers.Serializer):
    """Serializes a services.CurrencyTotals: cash in, cash out and profit for one currency."""

    currency = serializers.CharField()
    transactions_in = serializers.IntegerField()
    amount_received = money_field()
    transactions_out = serializers.IntegerField()
    amount_given = money_field()
    profit = money_field()
    profit_margin_percent = serializers.DecimalField(
        max_digits=None, decimal_places=2, allow_null=True, read_only=True
    )


class HistorySummarySerializer(serializers.Serializer):
    """Serializes a services.HistorySummary."""

    transactions = serializers.IntegerField()
    by_currency = CurrencyTotalsSerializer(many=True)


class ExchangeRateSerializer(serializers.Serializer):
    """Serializes a services.RateQuote."""

    from_currency = serializers.CharField()
    to_currency = serializers.CharField()
    exchange_rate = rate_field()
    inverse_rate = rate_field()
    rate_date = serializers.DateField()
    fetched_at = serializers.DateTimeField()
    cached = serializers.BooleanField()


class RatePointSerializer(serializers.Serializer):
    date = serializers.DateField()
    rate = rate_field()


class RateHistorySerializer(serializers.Serializer):
    """Serializes a services.RateHistory."""

    from_currency = serializers.CharField()
    to_currency = serializers.CharField()
    days = serializers.IntegerField()
    start_rate = rate_field()
    end_rate = rate_field()
    high = rate_field()
    low = rate_field()
    change_percent = serializers.DecimalField(max_digits=12, decimal_places=2)
    points = RatePointSerializer(many=True)


class MajorPairSerializer(serializers.Serializer):
    """Serializes a services.PairOverview."""

    pair = serializers.CharField()
    base = serializers.CharField()
    quote = serializers.CharField()
    rate = rate_field()
    previous_rate = rate_field()
    change_percent = serializers.DecimalField(max_digits=12, decimal_places=2)
    rate_date = serializers.DateField()
    history = RatePointSerializer(many=True)
