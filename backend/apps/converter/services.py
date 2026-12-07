"""
Business logic for the converter app.

Views call these functions; these functions use the exchange-rate provider
client (Twelve Data or Frankfurter, see rate_provider.py) and the database.
Nothing here touches HTTP requests or responses, so the same code serves the
REST API, management commands and tests.
"""

import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Max, QuerySet, Sum
from django.utils import timezone

from common.exceptions import ApplicationError

from . import money
from .rate_provider import RateNotAvailable, RatePoint, UpstreamBadResponse, get_rate_client
from .models import ConversionHistory, Currency, ExchangeRateCache, OfficeSettings

logger = logging.getLogger(__name__)

# The seven most traded currency pairs in the forex market ("the majors").
MAJOR_PAIRS = [
    ("EUR", "USD"),
    ("GBP", "USD"),
    ("USD", "JPY"),
    ("USD", "CHF"),
    ("AUD", "USD"),
    ("USD", "CAD"),
    ("NZD", "USD"),
]


# ===========================================================================
# Currencies
# ===========================================================================


@dataclass(frozen=True)
class SyncResult:
    total: int
    deactivated: int


def sync_currencies(client=None) -> SyncResult:
    """
    Insert or update every fiat currency the provider supports, and deactivate
    currencies it no longer lists. Existing `is_active` choices made in the
    admin are left alone, and so are stored symbols ($, €) when the provider
    has none (Twelve Data does not send them).
    """
    client = client or get_rate_client()
    # The HTTP call happens *before* the transaction starts: never hold a
    # database transaction open while waiting on the network.
    upstream = client.get_currencies()
    codes = [currency.code for currency in upstream]
    stored_symbols = dict(
        Currency.objects.filter(currency_code__in=codes).values_list("currency_code", "symbol")
    )

    # All-or-nothing: either the whole list is updated or nothing changes.
    with transaction.atomic():
        Currency.objects.bulk_create(
            [
                Currency(
                    currency_code=c.code,
                    currency_name=c.name,
                    symbol=c.symbol or stored_symbols.get(c.code, ""),
                )
                for c in upstream
            ],
            # PostgreSQL "INSERT ... ON CONFLICT (currency_code) DO UPDATE":
            # one query instead of 161 separate update_or_create() calls.
            update_conflicts=True,
            unique_fields=["currency_code"],
            update_fields=["currency_name", "symbol", "updated_at"],
        )
        deactivated = (
            Currency.objects.filter(is_active=True)
            .exclude(currency_code__in=codes)
            .update(is_active=False, updated_at=timezone.now())
        )

    logger.info(
        "Synced %d currencies from %s (%d deactivated)", len(codes), settings.FX_PROVIDER, deactivated
    )
    return SyncResult(total=len(codes), deactivated=deactivated)


def ensure_currencies_loaded(client=None) -> None:
    """Sync currencies when the table is empty, or refresh it when it is stale."""
    last_sync = Currency.objects.aggregate(last=Max("updated_at"))["last"]
    if last_sync is None:
        sync_currencies(client)  # nothing stored yet: this must succeed
        return

    max_age = timedelta(seconds=settings.FX_CURRENCY_SYNC_INTERVAL_SECONDS)
    if timezone.now() - last_sync > max_age:
        try:
            sync_currencies(client)
        except ApplicationError:
            # A stale list is still perfectly usable; try again next time.
            logger.warning("Currency refresh failed; continuing with the stored list")


def get_active_currencies():
    ensure_currencies_loaded()
    return Currency.objects.filter(is_active=True)


def get_supported_codes() -> set[str]:
    return set(get_active_currencies().values_list("currency_code", flat=True))


# ===========================================================================
# Exchange rates (with database cache)
# ===========================================================================


@dataclass(frozen=True)
class RateQuote:
    from_currency: str
    to_currency: str
    exchange_rate: Decimal
    rate_date: date
    fetched_at: datetime
    cached: bool

    @property
    def inverse_rate(self) -> Decimal:
        return money.invert_rate(self.exchange_rate)


def get_exchange_rate(from_currency: str, to_currency: str, client=None) -> RateQuote:
    """
    Current rate for a pair. Reuses the cached row while it is younger than
    FX_RATE_CACHE_TTL_SECONDS; otherwise asks the provider and updates the cache.
    """
    entry = ExchangeRateCache.objects.filter(
        base_currency=from_currency, target_currency=to_currency
    ).first()
    max_age = timedelta(seconds=settings.FX_RATE_CACHE_TTL_SECONDS)
    if entry and timezone.now() - entry.fetched_at < max_age:
        return _quote_from_entry(entry, cached=True)

    point = (client or get_rate_client()).get_rate(from_currency, to_currency)
    entry, _ = ExchangeRateCache.objects.update_or_create(
        base_currency=from_currency,
        target_currency=to_currency,
        defaults={
            "exchange_rate": _storable_rate(point.rate),
            "rate_date": point.date,
            "fetched_at": timezone.now(),
        },
    )
    return _quote_from_entry(entry, cached=False)


def _quote_from_entry(entry: ExchangeRateCache, cached: bool) -> RateQuote:
    return RateQuote(
        from_currency=entry.base_currency,
        to_currency=entry.target_currency,
        exchange_rate=entry.exchange_rate,
        rate_date=entry.rate_date,
        fetched_at=entry.fetched_at,
        cached=cached,
    )


def _storable_rate(rate: Decimal) -> Decimal:
    try:
        return money.normalize_rate(rate)
    except money.RateOutOfRange as exc:
        logger.error("Rejected rate from %s: %s", settings.FX_PROVIDER, exc)
        raise UpstreamBadResponse() from exc


# ===========================================================================
# Conversion
# ===========================================================================


def convert_currency(from_currency: str, to_currency: str, amount: Decimal, client=None) -> ConversionHistory:
    """
    Convert `amount` and save the result to the history.

    The converted amount is calculated from exactly the rate that is stored
    with the record, so amount x exchange_rate = converted_amount can be
    checked for every history row. The office margin in force right now is
    stored too, together with the amount it leaves for the customer.
    """
    quote = get_exchange_rate(from_currency, to_currency, client)
    margin = OfficeSettings.load().margin_percent
    market_amount = money.convert_amount(amount, quote.exchange_rate)
    record = ConversionHistory(
        from_currency=from_currency,
        to_currency=to_currency,
        amount=amount,
        exchange_rate=quote.exchange_rate,
        converted_amount=market_amount,
        margin_percent=margin,
        # given = market amount - margin % of the market amount; profit = market - given
        amount_given=money.amount_to_give(market_amount, margin),
        rate_date=quote.rate_date,
    )
    record.full_clean()  # model validation: last line of defence before the DB constraints
    record.save()
    return record


# ===========================================================================
# Conversion history: filters and totals (exchange-office monitoring)
# ===========================================================================


def filter_history(
    from_currency: str = "",
    to_currency: str = "",
    date_from: date | None = None,
    date_to: date | None = None,
    tz: tzinfo | None = None,
) -> QuerySet[ConversionHistory]:
    """
    Conversions, newest first, optionally limited to a currency pair and to
    the days date_from..date_to (both included).

    Days are calendar days in `tz` (the office's time zone, sent by the
    browser), so "today" in Kochi starts at 00:00 India time, not UTC.
    """
    history = ConversionHistory.objects.all()
    if from_currency:
        history = history.filter(from_currency=from_currency)
    if to_currency:
        history = history.filter(to_currency=to_currency)

    zone = tz or timezone.get_current_timezone()
    if date_from:
        history = history.filter(created_at__gte=_start_of_day(date_from, zone))
    if date_to:
        history = history.filter(created_at__lt=_start_of_day(date_to + timedelta(days=1), zone))
    return history


def _start_of_day(day: date, zone: tzinfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=zone)


@dataclass(frozen=True)
class CurrencyTotals:
    """
    The cash of one currency over a period:

    * in:  received from customers (the `amount` of conversions *from* it)
    * out: given to customers (the `amount_given` of conversions *to* it)
    * profit: what the office kept, earned in this currency (conversions to it)
    * profit margin: profit as a % of the market amount
    """

    currency: str
    transactions_in: int = 0
    amount_received: Decimal = Decimal("0.00")
    transactions_out: int = 0
    amount_given: Decimal = Decimal("0.00")
    market_amount: Decimal = Decimal("0.00")

    @property
    def profit(self) -> Decimal:
        return self.market_amount - self.amount_given

    @property
    def profit_margin_percent(self) -> Decimal | None:
        """Profit as a % of the market amount: the average margin. None if nothing went out."""
        if not self.market_amount:
            return None
        return money.percent_of(self.profit, self.market_amount)


@dataclass(frozen=True)
class HistorySummary:
    transactions: int
    by_currency: list[CurrencyTotals]


def summarize_history(history: QuerySet[ConversionHistory]) -> HistorySummary:
    """
    In, out and profit per currency for the given conversions. Amounts are
    never added across currencies: 100 INR + 5 EUR is not a meaningful number.
    """
    history = history.order_by()  # drop the default ordering, or it would split the groups
    received = {
        row["from_currency"]: row
        for row in history.values("from_currency").annotate(n=Count("id"), total=Sum("amount"))
    }
    given = {
        row["to_currency"]: row
        for row in history.values("to_currency").annotate(
            n=Count("id"), total=Sum("amount_given"), market=Sum("converted_amount")
        )
    }

    by_currency = []
    for code in received.keys() | given.keys():
        totals = {"currency": code}
        if code in received:
            totals.update(transactions_in=received[code]["n"], amount_received=received[code]["total"])
        if code in given:
            row = given[code]
            totals.update(transactions_out=row["n"], amount_given=row["total"], market_amount=row["market"])
        by_currency.append(CurrencyTotals(**totals))
    # Busiest currencies first.
    by_currency.sort(key=lambda t: (-(t.transactions_in + t.transactions_out), t.currency))

    return HistorySummary(transactions=sum(t.transactions_out for t in by_currency), by_currency=by_currency)


# ===========================================================================
# Market data: rate history (charts) and the major pairs board
# ===========================================================================


@dataclass(frozen=True)
class RateHistory:
    from_currency: str
    to_currency: str
    days: int
    points: list[RatePoint]
    start_rate: Decimal
    end_rate: Decimal
    high: Decimal
    low: Decimal
    change_percent: Decimal


def get_rate_history(from_currency: str, to_currency: str, days: int, client=None) -> RateHistory:
    """Daily rates for the last `days` days, plus high/low and % change over the period."""
    cache_key = f"fx:history:{from_currency}:{to_currency}:{days}"
    history = cache.get(cache_key)
    if history is not None:
        return history

    start = timezone.now().date() - timedelta(days=days)
    client = client or get_rate_client()
    points = sorted(
        (p for p in client.get_time_series(from_currency, [to_currency], start) if p.quote == to_currency),
        key=lambda p: p.date,
    )
    if not points:
        raise RateNotAvailable("No historical rates are available for this currency pair.")

    rates = [p.rate for p in points]
    history = RateHistory(
        from_currency=from_currency,
        to_currency=to_currency,
        days=days,
        points=points,
        start_rate=rates[0],
        end_rate=rates[-1],
        high=max(rates),
        low=min(rates),
        change_percent=money.percent_change(rates[0], rates[-1]),
    )
    cache.set(cache_key, history, settings.FX_MARKET_CACHE_TTL_SECONDS)
    return history


@dataclass(frozen=True)
class PairOverview:
    base: str
    quote: str
    rate: Decimal
    previous_rate: Decimal
    change_percent: Decimal
    rate_date: date
    history: list[RatePoint]

    @property
    def pair(self) -> str:
        return f"{self.base}/{self.quote}"


MAJORS_CACHE_KEY = "fx:majors"
_MAJORS_LOOKBACK_DAYS = 14


def get_major_pairs(client=None) -> list[PairOverview]:
    """
    Latest rate, change since the previous published rate, and a two-week
    trend for each major pair. Pairs sharing a base currency are fetched in
    one request (5 requests for 7 pairs), and the result is cached.
    """
    overview = cache.get(MAJORS_CACHE_KEY)
    if overview is not None:
        return overview

    start = timezone.now().date() - timedelta(days=_MAJORS_LOOKBACK_DAYS)

    quotes_by_base = defaultdict(list)
    for base, quote in MAJOR_PAIRS:
        quotes_by_base[base].append(quote)

    def fetch(base):
        # One client (and HTTP session) per thread: requests.Session is not
        # guaranteed to be thread-safe.
        return (client or get_rate_client()).get_time_series(base, quotes_by_base[base], start)

    # The requests are independent, so run them in parallel: the total wait
    # is roughly one request instead of five in a row. If any request fails,
    # pool.map re-raises its error here.
    with ThreadPoolExecutor(max_workers=len(quotes_by_base)) as pool:
        results = list(pool.map(fetch, quotes_by_base))

    series = defaultdict(list)
    for points in results:
        for point in points:
            series[(point.base, point.quote)].append(point)

    overview = []
    for base, quote in MAJOR_PAIRS:
        points = sorted(series.get((base, quote), []), key=lambda p: p.date)
        if not points:
            logger.warning("No market data for %s/%s", base, quote)
            continue
        latest = points[-1]
        previous = points[-2] if len(points) > 1 else latest
        overview.append(
            PairOverview(
                base=base,
                quote=quote,
                rate=latest.rate,
                previous_rate=previous.rate,
                change_percent=money.percent_change(previous.rate, latest.rate),
                rate_date=latest.date,
                history=points,
            )
        )

    if not overview:
        raise RateNotAvailable("Market data is not available right now.")
    cache.set(MAJORS_CACHE_KEY, overview, settings.FX_MARKET_CACHE_TTL_SECONDS)
    return overview
