"""
Root URL configuration for FXConvert.

    /admin/           Django admin (manage currencies and conversion history)
    /api/health/      Health check used by developers and by Render
    /api/...          Converter endpoints: currencies, rates, convert, history
    /api/dashboard/   Dashboard statistics
"""

from django.contrib import admin
from django.urls import include, path

from common.views import health_check

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/", include("apps.converter.urls")),
    path("api/dashboard/", include("apps.dashboard.urls")),
]

# Unknown URLs and crashes outside DRF views also get JSON instead of HTML
# error pages (only used when DEBUG is False).
handler404 = "common.views.json_page_not_found"
handler500 = "common.views.json_server_error"
