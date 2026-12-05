"""Django admin pages for managing currencies and inspecting rates/history."""

from django.contrib import admin

from .models import ConversionHistory, Currency, ExchangeRateCache


@admin.register(Currency)
class CurrencyAdmin(admin.ModelAdmin):
    list_display = ("currency_code", "currency_name", "symbol", "is_active", "updated_at")
    list_editable = ("is_active",)
    list_filter = ("is_active",)
    search_fields = ("currency_code", "currency_name")


@admin.register(ExchangeRateCache)
class ExchangeRateCacheAdmin(admin.ModelAdmin):
    list_display = ("base_currency", "target_currency", "exchange_rate", "rate_date", "fetched_at")
    search_fields = ("base_currency", "target_currency")
    readonly_fields = [field.name for field in ExchangeRateCache._meta.fields]


@admin.register(ConversionHistory)
class ConversionHistoryAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "from_currency",
        "to_currency",
        "amount",
        "exchange_rate",
        "converted_amount",
        "rate_date",
    )
    list_filter = ("from_currency", "to_currency")
    date_hierarchy = "created_at"
    # History records are immutable: viewable and deletable, never editable.
    readonly_fields = [field.name for field in ConversionHistory._meta.fields]

    def has_add_permission(self, request):
        return False
