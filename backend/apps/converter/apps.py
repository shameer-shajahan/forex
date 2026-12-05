from django.apps import AppConfig


class ConverterConfig(AppConfig):
    """Currencies, exchange rates, conversions and conversion history."""

    # Full Python path, because the app lives inside the `apps` package.
    name = "apps.converter"
    # Short label used in migrations and the admin: "converter".
    label = "converter"
    verbose_name = "Currency converter"
