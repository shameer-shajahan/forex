"""URL routes for the converter app (mounted under /api/ in config/urls.py)."""

from django.urls import path

from . import views

app_name = "converter"

urlpatterns = [
    path("currencies/", views.CurrencyListView.as_view(), name="currency-list"),
    path("rates/", views.ExchangeRateView.as_view(), name="exchange-rate"),
    path("rates/history/", views.RateHistoryView.as_view(), name="rate-history"),
    path("market/majors/", views.MajorPairsView.as_view(), name="major-pairs"),
    path("convert/", views.ConvertView.as_view(), name="convert"),
    path("history/", views.ConversionHistoryListView.as_view(), name="history-list"),
    path("history/<int:pk>/", views.ConversionHistoryDetailView.as_view(), name="history-detail"),
    path("settings/", views.OfficeSettingsView.as_view(), name="office-settings"),
]
