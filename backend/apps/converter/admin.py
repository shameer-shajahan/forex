"""Django admin pages for managing currencies and inspecting rates/history."""

from django.contrib import admin

from .models import ConversionHistory, Currency, ExchangeRateCache, OfficeSettings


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
        "margin_percent",
        "amount_given",
        "rate_date",
    )
    list_filter = ("from_currency", "to_currency")
    date_hierarchy = "created_at"
    # History records are immutable: viewable and deletable, never editable.
    readonly_fields = [field.name for field in ConversionHistory._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(OfficeSettings)
class OfficeSettingsAdmin(admin.ModelAdmin):
    """One row only: it can be changed, never added a second time or deleted."""

    list_display = ("__str__", "updated_at")

    def has_add_permission(self, request):
        return not OfficeSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
