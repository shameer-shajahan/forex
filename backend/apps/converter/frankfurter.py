"""
HTTP client for the Frankfurter exchange-rate API (https://frankfurter.dev/).

Used when FX_PROVIDER=frankfurter (twelvedata.py is the other provider). It:

* puts a timeout on every request (a hung provider must not hang our server),
* turns every failure into one of the ApplicationError subclasses in rate_provider.py,
* parses numbers straight into Decimal, so rates never pass through float,
* checks the response shape before returning plain Python data.

Frankfurter publishes *reference* rates (central banks and other public
sources), usually updated once per working day. They are not live bid/ask quotes.
"""

import json
import logging
from datetime import date
from decimal import Decimal

import requests
from django.conf import settings

# The errors and data classes are shared by every provider client; they are
# imported here so existing `from .frankfurter import ...` lines keep working.
from .rate_provider import ISO_CODE as _ISO_CODE
from .rate_provider import (  # noqa: F401
    CurrencyInfo,
    RateNotAvailable,
    RatePoint,
    UpstreamBadResponse,
    UpstreamTimeout,
    UpstreamUnavailable,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class FrankfurterClient:
    def __init__(self, base_url=None, timeout=None, session=None):
        self.base_url = (base_url or settings.FRANKFURTER_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.FRANKFURTER_TIMEOUT_SECONDS
        self.session = session or requests.Session()
        self.session.headers.update({"Accept": "application/json", "User-Agent": "FXConvert/1.0"})

    def get_currencies(self) -> list[CurrencyInfo]:
        """All fiat currencies (Frankfurter also lists crypto and metals; we skip those)."""
        data = self._get_json("/currencies")
        if not isinstance(data, list) or not data:
            raise _bad_response("currency list is empty or not a list")

        currencies = []
        for item in data:
            if not isinstance(item, dict):
                raise _bad_response("currency entry is not an object")
            code = str(item.get("iso_code") or "").upper()
            name = str(item.get("name") or "").strip()
            if item.get("type") != "currency" or not _ISO_CODE.match(code) or not name:
                continue
            symbol = str(item.get("symbol") or "")[:10]
            currencies.append(CurrencyInfo(code=code, name=name[:100], symbol=symbol))

        if not currencies:
            raise _bad_response("no fiat currencies in response")
        return currencies

    def get_rate(self, base: str, quote: str) -> RatePoint:
        """Latest rate for one pair: GET /rate/{base}/{quote}."""
        data = self._get_json(f"/rate/{base}/{quote}", not_found_error=RateNotAvailable)
        point = _parse_rate_point(data)
        if (point.base, point.quote) != (base, quote):
            raise _bad_response(f"asked for {base}/{quote}, got {point.base}/{point.quote}")
        return point

    def get_time_series(self, base: str, quotes: list[str], start: date, end: date | None = None) -> list[RatePoint]:
        """Daily rates from `start` to `end` (or today): GET /rates?base=..&quotes=..&from=..&to=.."""
        params = {"base": base, "quotes": ",".join(quotes), "from": start.isoformat()}
        if end:
            params["to"] = end.isoformat()
        data = self._get_json("/rates", params=params, not_found_error=RateNotAvailable)
        if not isinstance(data, list):
            raise _bad_response("time series is not a list")
        return [_parse_rate_point(item) for item in data]

    # -- internals -----------------------------------------------------------

    def _get_json(self, path, params=None, not_found_error=None):
        url = f"{self.base_url}{path}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.Timeout as exc:
            logger.warning("Frankfurter timed out after %ss: %s", self.timeout, url)
            raise UpstreamTimeout() from exc
        except requests.RequestException as exc:
            # DNS failure, connection refused, TLS error, ...
            logger.warning("Frankfurter connection error for %s: %s", url, exc)
            raise UpstreamUnavailable() from exc

        if response.status_code in (404, 422) and not_found_error:
            # Frankfurter answers 422 "invalid currency" / 404 for unknown pairs.
            logger.info("Frankfurter has no data for %s (HTTP %s)", url, response.status_code)
            raise not_found_error()
        if response.status_code == 429 or response.status_code >= 500:
            logger.warning("Frankfurter unavailable: HTTP %s for %s", response.status_code, url)
            raise UpstreamUnavailable()
        if response.status_code != 200:
            logger.error("Unexpected HTTP %s from Frankfurter for %s", response.status_code, url)
            raise UpstreamBadResponse()

        if not response.content.strip():
            raise _bad_response(f"empty body from {url}")
        try:
            # parse_float=Decimal: "3.6725" becomes Decimal("3.6725"), never a float.
            return json.loads(response.content, parse_float=Decimal)
        except ValueError as exc:
            raise _bad_response(f"invalid JSON from {url}") from exc


def _parse_rate_point(item) -> RatePoint:
    """Validate one {"date", "base", "quote", "rate"} object."""
    try:
        rate = item["rate"]
        point_date = date.fromisoformat(item["date"])
        base = str(item["base"]).upper()
        quote = str(item["quote"]).upper()
    except (KeyError, TypeError, ValueError) as exc:
        raise _bad_response(f"malformed rate object: {item!r}") from exc

    # JSON numbers arrive as Decimal (with a fraction) or int (without one).
    # Anything else (string, null, bool, NaN as float) is rejected.
    if isinstance(rate, bool) or not isinstance(rate, (Decimal, int)):
        raise _bad_response(f"rate is not a number: {rate!r}")
    rate = Decimal(rate)
    if not rate.is_finite() or rate <= 0:
        raise _bad_response(f"rate is not positive: {rate}")
    return RatePoint(base=base, quote=quote, rate=rate, date=point_date)


def _bad_response(reason):
    logger.error("Bad response from Frankfurter: %s", reason)
    return UpstreamBadResponse()
