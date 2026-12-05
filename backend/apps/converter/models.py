"""
Database models for the converter app.

* Every money value and rate is a DecimalField (never FloatField).
* CHECK constraints are enforced by PostgreSQL itself, so bad data is
  rejected even if application code has a bug.
"""

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Q

from . import money

CURRENCY_CODE_REGEX = r"^[A-Z]{3}$"

currency_code_validator = RegexValidator(
    regex=CURRENCY_CODE_REGEX,
    message="Currency code must be three upper-case letters (ISO 4217), e.g. USD.",
)


def currency_code_field(**kwargs):
    """A 3-letter ISO 4217 currency code column."""
    return models.CharField(max_length=3, validators=[currency_code_validator], **kwargs)


def margin_field(**kwargs):
    """An exchange-office margin in percent, 0.00 to 50.00."""
    return models.DecimalField(
        max_digits=money.MARGIN_MAX_DIGITS,
        decimal_places=money.MARGIN_DECIMAL_PLACES,
        validators=[MinValueValidator(0), MaxValueValidator(money.MAX_MARGIN_PERCENT)],
        **kwargs,
    )


MARGIN_IN_RANGE = Q(margin_percent__gte=0) & Q(margin_percent__lte=money.MAX_MARGIN_PERCENT)


def rate_field(**kwargs):
    """An exchange-rate column: 12 digits before and 16 after the decimal point."""
    return models.DecimalField(
        max_digits=money.RATE_MAX_DIGITS,
        decimal_places=money.RATE_DECIMAL_PLACES,
        **kwargs,
    )


class Currency(models.Model):
    """A currency supported by the converter, synced from the rate provider."""

    currency_code = currency_code_field(unique=True)
    currency_name = models.CharField(max_length=100)
    symbol = models.CharField(max_length=10, blank=True)
    is_active = models.BooleanField(
        default=True,
        help_text="Inactive currencies are hidden from the API and cannot be converted.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["currency_code"]
        verbose_name_plural = "currencies"
        constraints = [
            models.CheckConstraint(
                condition=Q(currency_code__regex=CURRENCY_CODE_REGEX),
                name="currency_code_is_iso_format",
            ),
        ]

    def __str__(self):
        return f"{self.currency_code} - {self.currency_name}"


class ExchangeRateCache(models.Model):
    """
    The most recently fetched rate for one currency pair (one row per pair).

    Rows younger than settings.FX_RATE_CACHE_TTL_SECONDS are reused instead
    of calling the rate provider again. The dashboard also shows them as
    "latest retrieved rates".
    """

    base_currency = currency_code_field()
    target_currency = currency_code_field()
    exchange_rate = rate_field()
    rate_date = models.DateField(help_text="The date the provider published this rate for.")
    fetched_at = models.DateTimeField(db_index=True, help_text="When FXConvert fetched it.")

    class Meta:
        ordering = ["-fetched_at"]
        verbose_name = "cached exchange rate"
        constraints = [
            models.UniqueConstraint(
                fields=["base_currency", "target_currency"],
                name="unique_cached_rate_per_pair",
            ),
            models.CheckConstraint(
                condition=Q(exchange_rate__gt=0),
                name="cached_rate_is_positive",
            ),
            models.CheckConstraint(
                condition=~Q(base_currency=F("target_currency")),
                name="cached_rate_currencies_differ",
            ),
        ]

    def __str__(self):
        return f"{self.base_currency}/{self.target_currency} = {self.exchange_rate} ({self.rate_date})"


class OfficeSettings(models.Model):
    """
    Exchange-office settings: a single row, read with OfficeSettings.load().

    The margin is set once and applied to every new conversion: the customer
    receives the market amount minus this percentage, and the difference is
    the office's profit.
    """

    SINGLETON_ID = 1

    margin_percent = margin_field(
        default=0,
        help_text="Taken from the market amount of every new conversion, e.g. 1.50 for 1.5%.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = "office settings"
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="office_settings_single_row"),
            models.CheckConstraint(condition=MARGIN_IN_RANGE, name="office_margin_in_range"),
        ]

    def __str__(self):
        return f"Office margin {self.margin_percent}%"

    @classmethod
    def load(cls) -> "OfficeSettings":
        """The settings row, created with a 0% margin the first time."""
        settings, _ = cls.objects.get_or_create(pk=cls.SINGLETON_ID)
        return settings


class ConversionHistory(models.Model):
    """
    One completed conversion. Treated as an immutable record: currency codes
    are stored as text (not foreign keys) so the record stays exactly as it
    happened even if the Currency table changes later.

    The office margin is copied into each record, so changing the margin in
    the settings never changes what earlier customers were given.
    """

    from_currency = currency_code_field()
    to_currency = currency_code_field()
    amount = models.DecimalField(
        max_digits=money.AMOUNT_MAX_DIGITS,
        decimal_places=money.AMOUNT_DECIMAL_PLACES,
        validators=[MinValueValidator(money.MIN_AMOUNT)],
    )
    exchange_rate = rate_field()
    converted_amount = models.DecimalField(
        max_digits=money.CONVERTED_MAX_DIGITS,
        decimal_places=money.AMOUNT_DECIMAL_PLACES,
        help_text="The amount at the market rate.",
    )
    margin_percent = margin_field(default=0, help_text="The office margin when this conversion was made.")
    amount_given = models.DecimalField(
        max_digits=money.CONVERTED_MAX_DIGITS,
        decimal_places=money.AMOUNT_DECIMAL_PLACES,
        help_text="Cash handed to the customer: the market amount minus the margin.",
    )
    rate_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "conversion history"
        indexes = [
            # History list and "recent activity", newest first.
            models.Index(fields=["-created_at"], name="history_created_idx"),
            # History filtered by currency pair.
            models.Index(
                fields=["from_currency", "to_currency", "-created_at"],
                name="history_pair_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="history_amount_is_positive"),
            models.CheckConstraint(condition=Q(exchange_rate__gt=0), name="history_rate_is_positive"),
            models.CheckConstraint(
                condition=Q(converted_amount__gte=0),
                name="history_converted_amount_not_negative",
            ),
            models.CheckConstraint(
                condition=~Q(from_currency=F("to_currency")),
                name="history_currencies_differ",
            ),
            models.CheckConstraint(condition=MARGIN_IN_RANGE, name="history_margin_in_range"),
            # The customer never gets more than the market amount, so the
            # office profit is never negative.
            models.CheckConstraint(
                condition=Q(amount_given__gte=0) & Q(amount_given__lte=F("converted_amount")),
                name="history_amount_given_in_range",
            ),
        ]

    def __str__(self):
        return f"{self.amount} {self.from_currency} -> {self.amount_given} {self.to_currency}"

    def clean(self):
        """Model-level validation (runs in full_clean() and the admin)."""
        super().clean()
        if self.from_currency and self.from_currency == self.to_currency:
            raise ValidationError({"to_currency": "Source and target currencies must be different."})

    @property
    def inverse_rate(self):
        """Rate in the opposite direction, e.g. 1 AED = 0.2723 USD."""
        return money.invert_rate(self.exchange_rate)

    @property
    def office_rate(self):
        """The rate the customer effectively got: the market rate minus the margin."""
        return money.office_rate(self.exchange_rate, self.margin_percent)

    @property
    def profit(self):
        """What the office kept, in the target currency."""
        return self.converted_amount - self.amount_given
