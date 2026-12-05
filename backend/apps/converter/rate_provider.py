"""
What every exchange-rate provider client shares, and how to get the one in use.

Two clients implement the same three methods:

* ``get_currencies() -> list[CurrencyInfo]``
* ``get_rate(base, quote) -> RatePoint``
* ``get_time_series(base, quotes, start, end=None) -> list[RatePoint]``

``FrankfurterClient`` (frankfurter.py) and ``TwelveDataClient`` (twelvedata.py).
The FX_PROVIDER setting chooses between them; services call get_rate_client()
and never name a provider themselves.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.conf import settings
from rest_framework import status

from common.exceptions import ApplicationError

ISO_CODE = re.compile(r"^[A-Z]{3}$")


# ---------------------------------------------------------------------------
# Errors (the API exception handler converts these into JSON responses)
# ---------------------------------------------------------------------------


class UpstreamTimeout(ApplicationError):
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    code = "upstream_timeout"
    default_message = "The exchange-rate provider took too long to respond. Please try again."


class UpstreamUnavailable(ApplicationError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "upstream_unavailable"
    default_message = "The exchange-rate provider is unavailable right now. Please try again later."


class UpstreamRateLimited(ApplicationError):
    """
    The provider's per-minute limit is used up. Raise it with
    details={"retry_after": seconds}: the API then also sends a Retry-After
    header, and the React app counts down and retries by itself.
    """

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "upstream_rate_limited"
    default_message = (
        "The exchange-rate provider's request limit has been reached. Please try again in a minute."
    )


class UpstreamDailyLimit(ApplicationError):
    """The provider's daily limit is used up: retrying within minutes will not help."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "upstream_daily_limit"
    default_message = (
        "The exchange-rate provider's daily request limit has been reached. "
        "New rates will be available again tomorrow."
    )


class UpstreamBadResponse(ApplicationError):
    status_code = status.HTTP_502_BAD_GATEWAY
    code = "upstream_bad_response"
    default_message = "The exchange-rate provider returned an unexpected response. Please try again later."


class RateNotAvailable(ApplicationError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "rate_not_available"
    default_message = "No exchange rate is available for this currency pair."


# ---------------------------------------------------------------------------
# Data returned by the clients
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RatePoint:
    """One rate: 1 `base` = `rate` `quote`, as published for `date`."""

    base: str
    quote: str
    rate: Decimal
    date: date


@dataclass(frozen=True)
class CurrencyInfo:
    code: str
    name: str
    symbol: str


# ---------------------------------------------------------------------------
# The client in use
# ---------------------------------------------------------------------------


def get_rate_client():
    """A new client for the provider named by settings.FX_PROVIDER."""
    # Imported here: both client modules import this one.
    if settings.FX_PROVIDER == "frankfurter":
        from .frankfurter import FrankfurterClient

        return FrankfurterClient()

    from .twelvedata import TwelveDataClient

    return TwelveDataClient()
