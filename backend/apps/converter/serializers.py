"""
Serializers: validate incoming data and shape outgoing JSON.

Input serializers check *everything* about a request before any service runs,
so services can trust their arguments. Output decimals are sent as strings.
"""

import re

from rest_framework import serializers

from . import money, services
from .models import ConversionHistory, Currency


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


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


class CurrencySerializer(serializers.ModelSerializer):
    class Meta:
        model = Currency
        fields = ["currency_code", "currency_name", "symbol"]


class ConversionHistorySerializer(serializers.ModelSerializer):
    exchange_rate = rate_field()
    inverse_rate = rate_field()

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
            "rate_date",
            "created_at",
        ]
        read_only_fields = fields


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
