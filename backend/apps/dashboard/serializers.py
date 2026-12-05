"""Serializers for the dashboard statistics response."""

from rest_framework import serializers

from apps.converter.serializers import ConversionHistorySerializer, rate_field


class TopCurrencySerializer(serializers.Serializer):
    currency_code = serializers.CharField()
    currency_name = serializers.CharField()
    count = serializers.IntegerField()


class TopPairSerializer(serializers.Serializer):
    from_currency = serializers.CharField()
    to_currency = serializers.CharField()
    count = serializers.IntegerField()
    last_converted_at = serializers.DateTimeField()


class LatestRateSerializer(serializers.Serializer):
    from_currency = serializers.CharField(source="base_currency")
    to_currency = serializers.CharField(source="target_currency")
    exchange_rate = rate_field()
    rate_date = serializers.DateField()
    fetched_at = serializers.DateTimeField()


class WeekdayActivitySerializer(serializers.Serializer):
    weekday = serializers.IntegerField()
    label = serializers.CharField()
    count = serializers.IntegerField()


class DashboardSerializer(serializers.Serializer):
    """Serializes a services.DashboardStats."""

    total_conversions = serializers.IntegerField()
    conversions_today = serializers.IntegerField()
    unique_pairs = serializers.IntegerField()
    top_currencies = TopCurrencySerializer(many=True)
    top_pairs = TopPairSerializer(many=True)
    recent_conversions = ConversionHistorySerializer(many=True)
    latest_rates = LatestRateSerializer(many=True)
    weekday_activity = WeekdayActivitySerializer(many=True)
    activity_weeks = serializers.IntegerField()
