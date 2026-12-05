"""
Dashboard statistics, computed with database aggregation (COUNT / GROUP BY)
so PostgreSQL does the work instead of Python loops over every row.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Count, Max, Q
from django.db.models.functions import ExtractIsoWeekDay
from django.utils import timezone

from apps.converter.models import ConversionHistory, Currency, ExchangeRateCache

TOP_LIMIT = 5
RECENT_LIMIT = 5
LATEST_RATES_LIMIT = 8
ACTIVITY_WEEKS = 4
WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


@dataclass(frozen=True)
class DashboardStats:
    total_conversions: int
    conversions_today: int
    unique_pairs: int
    top_currencies: list[dict]
    top_pairs: list[dict]
    recent_conversions: list[ConversionHistory]
    latest_rates: list[ExchangeRateCache]
    weekday_activity: list[dict]
    activity_weeks: int = ACTIVITY_WEEKS


def get_dashboard_stats() -> DashboardStats:
    history = ConversionHistory.objects.all()
    start_of_today = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)

    # One query, two counts: SELECT COUNT(*), COUNT(*) FILTER (WHERE ...) ...
    totals = history.aggregate(
        total=Count("id"),
        today=Count("id", filter=Q(created_at__gte=start_of_today)),
    )

    pair_counts = (
        history.values("from_currency", "to_currency")
        .annotate(count=Count("id"), last_converted_at=Max("created_at"))
        .order_by("-count", "-last_converted_at")
    )

    return DashboardStats(
        total_conversions=totals["total"],
        conversions_today=totals["today"],
        unique_pairs=pair_counts.count(),
        top_currencies=_top_currencies(history),
        top_pairs=list(pair_counts[:TOP_LIMIT]),
        recent_conversions=list(history[:RECENT_LIMIT]),
        latest_rates=list(ExchangeRateCache.objects.all()[:LATEST_RATES_LIMIT]),
        weekday_activity=_weekday_activity(history),
    )


def _weekday_activity(history) -> list[dict]:
    """Conversions per weekday (Monday first) over the last ACTIVITY_WEEKS weeks, in UTC."""
    since = timezone.now() - timedelta(weeks=ACTIVITY_WEEKS)
    rows = (
        history.filter(created_at__gte=since)
        .annotate(weekday=ExtractIsoWeekDay("created_at"))  # 1 = Monday ... 7 = Sunday
        .values("weekday")
        .annotate(count=Count("id"))
        .order_by()
    )
    counts = {row["weekday"]: row["count"] for row in rows}
    return [
        {"weekday": number, "label": label, "count": counts.get(number, 0)}
        for number, label in enumerate(WEEKDAY_LABELS, start=1)
    ]


def _top_currencies(history) -> list[dict]:
    """Most used currencies, counting both sides of each conversion."""
    usage = Counter()
    for field in ("from_currency", "to_currency"):
        for row in history.values(field).annotate(count=Count("id")).order_by():
            usage[row[field]] += row["count"]

    top = usage.most_common(TOP_LIMIT)
    names = dict(
        Currency.objects.filter(currency_code__in=[code for code, _ in top]).values_list(
            "currency_code", "currency_name"
        )
    )
    return [
        {"currency_code": code, "currency_name": names.get(code, ""), "count": count}
        for code, count in top
    ]
