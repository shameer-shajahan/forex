"""
Money and exchange-rate arithmetic.

Pure functions only (no database, no HTTP), so every rule can be unit-tested.

Rules:
* Only ``Decimal`` is used: never ``float``.
* Multiplication/division runs with 50 significant digits, so the maths itself
  never rounds. We round exactly once, at the end, with an explicit rule.
* Converted amounts use ROUND_HALF_UP (0.005 -> 0.01), the rounding people
  expect on financial documents.
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, localcontext

# Column sizes. models.py uses these so the database and the maths agree.
AMOUNT_MAX_DIGITS = 14
AMOUNT_DECIMAL_PLACES = 2
CONVERTED_MAX_DIGITS = 24
RATE_MAX_DIGITS = 28
RATE_DECIMAL_PLACES = 16

MIN_AMOUNT = Decimal("0.01")
MAX_AMOUNT = Decimal("1000000000")  # one billion

MONEY_QUANTUM = Decimal("0.01")
RATE_QUANTUM = Decimal(1).scaleb(-RATE_DECIMAL_PLACES)  # Decimal("1E-16")
PERCENT_QUANTUM = Decimal("0.01")

# Exchange-office margin, as a percentage of the market amount (e.g. 1.50).
MARGIN_MAX_DIGITS = 4
MARGIN_DECIMAL_PLACES = 2
MAX_MARGIN_PERCENT = Decimal("50")

_CALCULATION_PRECISION = 50


class RateOutOfRange(ValueError):
    """The rate is zero/negative or too large to store."""


def normalize_rate(rate: Decimal) -> Decimal:
    """
    Make a rate fit the database column: positive, at most 16 decimal places,
    at most 12 digits before the decimal point.

    Real fiat rates use at most ~11 decimal places, so the rounding step is
    only a safety net.
    """
    if not isinstance(rate, Decimal) or not rate.is_finite() or rate <= 0:
        raise RateOutOfRange(f"Invalid exchange rate: {rate!r}")
    if rate.as_tuple().exponent < -RATE_DECIMAL_PLACES:
        rate = rate.quantize(RATE_QUANTUM, rounding=ROUND_HALF_EVEN)
    max_integer_digits = RATE_MAX_DIGITS - RATE_DECIMAL_PLACES
    if rate <= 0 or rate.adjusted() >= max_integer_digits:
        raise RateOutOfRange(f"Exchange rate out of range: {rate}")
    return rate


def convert_amount(amount: Decimal, rate: Decimal) -> Decimal:
    """amount x rate, rounded half-up to 2 decimal places."""
    with localcontext() as ctx:
        ctx.prec = _CALCULATION_PRECISION
        return (amount * rate).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def amount_to_give(market_amount: Decimal, margin_percent: Decimal) -> Decimal:
    """
    What an exchange office hands the customer: the market amount minus the
    margin percentage *of the market amount*, rounded half-up to 2 decimals.

        market amount 9312.28 INR, 2% margin -> give 9126.03 INR
        (9312.28 - 2% of 9312.28 = 9312.28 - 186.2456; the office keeps 186.25)

    It starts from the market amount as shown (already rounded to cents), so
    anyone can check it with a calculator. The profit is market amount minus
    this amount, and is never negative.
    """
    with localcontext() as ctx:
        ctx.prec = _CALCULATION_PRECISION
        return (market_amount * (100 - margin_percent) / 100).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def office_rate(rate: Decimal, margin_percent: Decimal) -> Decimal:
    """The office's own rate: the market rate minus the margin, e.g. 93.1228 at 1.5% -> 91.725958."""
    with localcontext() as ctx:
        ctx.prec = _CALCULATION_PRECISION
        return (rate * (100 - margin_percent) / 100).quantize(RATE_QUANTUM, rounding=ROUND_HALF_EVEN)


def invert_rate(rate: Decimal) -> Decimal:
    """1 / rate, e.g. USD->AED 3.6725 gives AED->USD 0.2722940776038121."""
    with localcontext() as ctx:
        ctx.prec = _CALCULATION_PRECISION
        return (Decimal(1) / rate).quantize(RATE_QUANTUM, rounding=ROUND_HALF_EVEN)


def percent_of(part: Decimal, whole: Decimal) -> Decimal:
    """part as a percentage of whole, rounded half-up to 2 decimals: 139.68 of 9312.28 -> 1.50"""
    with localcontext() as ctx:
        ctx.prec = _CALCULATION_PRECISION
        return (part / whole * 100).quantize(PERCENT_QUANTUM, rounding=ROUND_HALF_UP)


def percent_change(old: Decimal, new: Decimal) -> Decimal:
    """Percentage change from old to new, rounded to 2 decimal places."""
    with localcontext() as ctx:
        ctx.prec = _CALCULATION_PRECISION
        return ((new - old) / old * 100).quantize(PERCENT_QUANTUM, rounding=ROUND_HALF_UP)
