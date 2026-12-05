"""
HTTP client for the Twelve Data API (https://twelvedata.com/docs).

Used when FX_PROVIDER=twelvedata (the default). Like the Frankfurter client,
it puts a timeout on every request, turns every failure into one of the
ApplicationError subclasses in rate_provider.py, parses numbers straight into
Decimal and checks the response shape before returning plain Python data.

Twelve Data charges API credits: one per currency pair in each request,
including pairs that turn out not to exist. The free Basic plan allows
8 credits a minute and 800 a day, so this client spends them carefully:

* Latest rates come from /exchange_rate, which works for any pair.
* Daily history comes from /time_series, which only knows the pairs Twelve
  Data lists (about 1,400). Every pair is first requested as written, all in
  one batch. Only the pairs that fail are then built from listed ones: the
  inverse pair, flipped (INR/AED from AED/INR), or a cross through US dollars
  (INR/JPY from USD/INR and USD/JPY).
* The list of pairs (/forex_pairs) is fetched at most once a day per process,
  and the currency sync uses the same copy.

Rates are mid-market prices that move during trading hours. The history uses
each day's closing price.
"""

import json
import logging
import threading
from dataclasses import dataclass
from functools import cache as memoize
from pathlib import Path
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext

import requests
from django.conf import settings
from django.core.cache import cache

from . import money
from .rate_provider import (
    ISO_CODE,
    CurrencyInfo,
    RateNotAvailable,
    RatePoint,
    UpstreamBadResponse,
    UpstreamDailyLimit,
    UpstreamRateLimited,
    UpstreamTimeout,
    UpstreamUnavailable,
)

logger = logging.getLogger(__name__)

PAIRS_CACHE_KEY = "fx:twelvedata:pairs"
# Twelve Data returns at most this many values per series (its default is 30).
MAX_OUTPUT_SIZE = 5000
# Inverse and cross rates are calculated with this many significant digits,
# then rounded once to the precision the database stores.
_CALCULATION_PRECISION = 50

# Several threads may need the pair list at once (the major pairs are fetched
# in parallel): this lock makes sure only one of them pays for it.
_pairs_lock = threading.Lock()


@dataclass(frozen=True)
class PairCatalogue:
    """Twelve Data's forex pairs ("EUR/USD", ...) and the currency names they use."""

    pairs: frozenset[str]
    names: dict[str, str]


class TwelveDataClient:
    def __init__(self, api_key=None, base_url=None, timeout=None, session=None):
        self.base_url = (base_url or settings.TWELVEDATA_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.TWELVEDATA_TIMEOUT_SECONDS
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/json",
                "User-Agent": "FXConvert/1.0",
                # In a header rather than the URL, so the key never appears in logs.
                "Authorization": f"apikey {api_key or settings.TWELVEDATA_API_KEY}",
            }
        )

    # -- the provider interface ------------------------------------------------

    def get_currencies(self) -> list[CurrencyInfo]:
        """Every currency that appears in one of Twelve Data's forex pairs."""
        names = self._catalogue().names
        # Twelve Data has no currency symbols ($, €), so they come from a list
        # shipped with the code; a new database would otherwise have none.
        symbols = bundled_symbols()
        return [
            CurrencyInfo(code=code, name=name[:100], symbol=symbols.get(code, ""))
            for code, name in sorted(names.items())
        ]

    def get_rate(self, base: str, quote: str) -> RatePoint:
        """Latest rate for any pair: GET /exchange_rate?symbol=BASE/QUOTE (1 credit)."""
        symbol = f"{base}/{quote}"
        data = self._get_json("/exchange_rate", {"symbol": symbol})
        if not isinstance(data, dict):
            raise _bad_response("exchange rate is not an object")
        if str(data.get("symbol") or "").upper() != symbol:
            raise _bad_response(f"asked for {symbol}, got {data.get('symbol')!r}")

        rate = _positive_decimal(data.get("rate"))
        timestamp = data.get("timestamp")
        if isinstance(timestamp, bool) or not isinstance(timestamp, int):
            raise _bad_response(f"timestamp is not a whole number: {timestamp!r}")
        try:
            rate_date = datetime.fromtimestamp(timestamp, tz=UTC).date()
        except (OverflowError, OSError, ValueError) as exc:
            raise _bad_response(f"timestamp out of range: {timestamp!r}") from exc
        return RatePoint(base=base, quote=quote, rate=rate, date=rate_date)

    def get_time_series(self, base: str, quotes: list[str], start: date, end: date | None = None) -> list[RatePoint]:
        """
        Daily closing rates from `start` to `end` (or today), both included.
        Pairs with no data are left out, as with Frankfurter.
        """
        quotes = [quote for quote in dict.fromkeys(quotes) if quote != base]
        symbols = {quote: f"{base}/{quote}" for quote in quotes}
        series = self._fetch_series(list(symbols.values()), start, end)

        points = []
        missing = []
        for quote, symbol in symbols.items():
            if symbol in series:
                points.extend(
                    RatePoint(base=base, quote=quote, rate=rate, date=day) for day, rate in series[symbol].items()
                )
            else:
                missing.append(quote)
        if missing:
            points.extend(self._derived_series(base, missing, start, end))
        return points

    # -- history for pairs Twelve Data does not list ---------------------------

    def _derived_series(self, base, quotes, start, end) -> list[RatePoint]:
        listed = self._catalogue().pairs
        routes = {}
        for quote in quotes:
            route = _route(base, quote, listed)
            if route is None:
                logger.info("Twelve Data has no history for %s/%s", base, quote)
            else:
                routes[quote] = route

        symbols = sorted({symbol for route in routes.values() for symbol, _ in route})
        series = self._fetch_series(symbols, start, end)

        points = []
        for quote, route in routes.items():
            legs = [(series.get(symbol), power) for symbol, power in route]
            if not all(values for values, _ in legs):
                continue
            common_days = set.intersection(*(set(values) for values, _ in legs))
            for day in sorted(common_days):
                rate = _combine([(values[day], power) for values, power in legs])
                if rate > 0:
                    points.append(RatePoint(base=base, quote=quote, rate=rate, date=day))
        return points

    # -- requests --------------------------------------------------------------

    def _fetch_series(self, symbols, start, end) -> dict[str, dict[date, Decimal]]:
        """
        Daily closes for each symbol, in one request: {symbol: {date: close}}.
        Symbols Twelve Data does not know are left out.
        """
        if not symbols:
            return {}
        params = {
            "symbol": ",".join(symbols),
            "interval": "1day",
            "start_date": start.isoformat(),
            "outputsize": MAX_OUTPUT_SIZE,
            "order": "asc",
        }
        if end:
            # Twelve Data's end_date is exclusive; ours is inclusive.
            params["end_date"] = (end + timedelta(days=1)).isoformat()

        try:
            data = self._get_json("/time_series", params)
        except RateNotAvailable:
            return {}  # none of the symbols is known
        # One symbol: the series itself. Several: {symbol: series, ...}.
        if len(symbols) == 1:
            data = {symbols[0]: data}
        if not isinstance(data, dict):
            raise _bad_response("time series batch is not an object")

        result = {}
        for symbol in symbols:
            entry = data.get(symbol)
            if not isinstance(entry, dict):
                raise _bad_response(f"no time series for {symbol}")
            if entry.get("status") == "error":
                try:
                    _raise_for_error(entry.get("code"), entry.get("message"), f"/time_series {symbol}")
                except RateNotAvailable:
                    continue  # this symbol is unknown; the others may be fine
            values = entry.get("values")
            if not isinstance(values, list):
                raise _bad_response(f"values for {symbol} is not a list")
            closes = {}
            for item in values:
                try:
                    day = date.fromisoformat(str(item["datetime"])[:10])
                    close = item["close"]
                except (KeyError, TypeError, ValueError) as exc:
                    raise _bad_response(f"malformed value for {symbol}: {item!r}") from exc
                if day >= start and (end is None or day <= end):
                    closes[day] = _positive_decimal(close)
            if closes:
                result[symbol] = closes
        return result

    def _catalogue(self) -> PairCatalogue:
        """The pair list, from the cache or (at most once a day) from /forex_pairs."""
        catalogue = cache.get(PAIRS_CACHE_KEY)
        if catalogue is not None:
            return catalogue
        with _pairs_lock:
            catalogue = cache.get(PAIRS_CACHE_KEY)  # another thread may have fetched it meanwhile
            if catalogue is None:
                catalogue = self._fetch_catalogue()
                cache.set(PAIRS_CACHE_KEY, catalogue, settings.FX_CURRENCY_SYNC_INTERVAL_SECONDS)
        return catalogue

    def _fetch_catalogue(self) -> PairCatalogue:
        data = self._get_json("/forex_pairs")
        items = data.get("data") if isinstance(data, dict) else None
        if not isinstance(items, list) or not items:
            raise _bad_response("forex pair list is empty or not a list")

        pairs = set()
        names = {}
        for item in items:
            if not isinstance(item, dict):
                raise _bad_response("forex pair entry is not an object")
            base, _, quote = str(item.get("symbol") or "").upper().partition("/")
            if not (ISO_CODE.match(base) and ISO_CODE.match(quote)):
                continue
            pairs.add(f"{base}/{quote}")
            for code, name in ((base, item.get("currency_base")), (quote, item.get("currency_quote"))):
                name = str(name or "").strip()
                if name:
                    names.setdefault(code, name)

        if not pairs or not names:
            raise _bad_response("no usable pairs in forex pair list")
        return PairCatalogue(pairs=frozenset(pairs), names=names)

    def _get_json(self, path, params=None):
        url = f"{self.base_url}{path}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.Timeout as exc:
            logger.warning("Twelve Data timed out after %ss: %s %s", self.timeout, url, params)
            raise UpstreamTimeout() from exc
        except requests.RequestException as exc:
            # DNS failure, connection refused, TLS error, ...
            logger.warning("Twelve Data connection error for %s: %s", url, exc)
            raise UpstreamUnavailable() from exc

        try:
            # parse_float=Decimal: 3.67253 becomes Decimal("3.67253"), never a float.
            body = json.loads(response.content, parse_float=Decimal) if response.content.strip() else None
        except ValueError:
            body = None

        # Errors come as {"code": 404, "message": "...", "status": "error"}.
        if isinstance(body, dict) and body.get("status") == "error":
            _raise_for_error(body.get("code") or response.status_code, body.get("message"), f"{url} {params}")
        if response.status_code != 200:
            _raise_for_error(response.status_code, None, f"{url} {params}")
        if body is None:
            raise _bad_response(f"empty or invalid JSON from {url}")
        return body


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _raise_for_error(code, message, where):
    """Turn a Twelve Data error code into the matching ApplicationError."""
    code = code if isinstance(code, int) and not isinstance(code, bool) else 0
    if code in (400, 404):
        # Unknown symbol, or no data for the requested dates.
        logger.info("Twelve Data has no data for %s: %s", where, message)
        raise RateNotAvailable()
    if code == 429:
        text = str(message or "").lower()
        if "day" in text and "minute" not in text:
            # "You have run out of API credits for the day."
            logger.warning("Twelve Data daily API credits used up (800 a day on the free plan): %s", message)
            raise UpstreamDailyLimit()
        logger.warning("Twelve Data API credits used up for this minute (8 on the free plan): %s", message)
        raise UpstreamRateLimited(details={"retry_after": seconds_until_next_minute()})
    if code in (401, 403):
        # Wrong key, or the endpoint is not part of the plan: fixable only by us.
        logger.error("Twelve Data refused the request (code %s). Check TWELVEDATA_API_KEY: %s", code, message)
        raise UpstreamUnavailable()
    if code >= 500:
        logger.warning("Twelve Data unavailable (code %s) for %s: %s", code, where, message)
        raise UpstreamUnavailable()
    logger.error("Unexpected error (code %s) from Twelve Data for %s: %s", code, where, message)
    raise UpstreamBadResponse()


@memoize
def bundled_symbols() -> dict[str, str]:
    """{"USD": "$", ...} from currency_symbols.json (taken from Frankfurter's list)."""
    path = Path(__file__).with_name("currency_symbols.json")
    return {code: str(symbol)[:10] for code, symbol in json.loads(path.read_text(encoding="utf-8")).items()}


def seconds_until_next_minute(now=None) -> int:
    """
    How long until Twelve Data's per-minute credits reset. They reset at the
    start of each clock minute; one extra second allows for clock drift.
    """
    now = now or datetime.now(UTC)
    return 61 - now.second


def _route(base, quote, listed):
    """
    Listed symbols that make up base/quote, each with a power: 1 to use the
    rate as it is, -1 to use its inverse. None when there is no way to build it.
    The pair as written was already tried, so this starts with its inverse.
    """
    if f"{quote}/{base}" in listed:
        return [(f"{quote}/{base}", -1)]
    if "USD" in (base, quote):
        return None
    # base/quote = base/USD x USD/quote
    first, second = _leg(base, "USD", listed), _leg("USD", quote, listed)
    return [first, second] if first and second else None


def _leg(a, b, listed):
    if f"{a}/{b}" in listed:
        return (f"{a}/{b}", 1)
    if f"{b}/{a}" in listed:
        return (f"{b}/{a}", -1)
    return None


def _combine(factors):
    """Multiply rates (power 1) and divide by inverted ones (power -1), rounding once."""
    with localcontext() as ctx:
        ctx.prec = _CALCULATION_PRECISION
        rate = Decimal(1)
        for value, power in factors:
            rate = rate * value if power == 1 else rate / value
        return rate.quantize(money.RATE_QUANTUM, rounding=ROUND_HALF_EVEN)


def _positive_decimal(value) -> Decimal:
    """A rate as Decimal. Twelve Data sends JSON numbers or numeric strings."""
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, str)):
        raise _bad_response(f"rate is not a number: {value!r}")
    try:
        rate = Decimal(value)
    except InvalidOperation as exc:
        raise _bad_response(f"rate is not a number: {value!r}") from exc
    if not rate.is_finite() or rate <= 0:
        raise _bad_response(f"rate is not positive: {rate}")
    return rate


def _bad_response(reason):
    logger.error("Bad response from Twelve Data: %s", reason)
    return UpstreamBadResponse()
