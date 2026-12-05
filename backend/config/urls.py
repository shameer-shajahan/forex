"""
Root URL configuration for FXConvert.

    /admin/           Django admin (manage currencies and conversion history)
    /api/health/      Health check used by developers and by Render
    /api/...          Converter endpoints: currencies, rates, convert, history
    /api/dashboard/   Dashboard statistics
    /api/<anything else>  JSON 404, even with DEBUG on
"""

from django.contrib import admin
from django.urls import include, path, re_path

from common.views import health_check, json_page_not_found

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/", include("apps.converter.urls")),
    path("api/dashboard/", include("apps.dashboard.urls")),
    # Must stay last. Django's handler404 below only applies when DEBUG is
    # False, so without this, an unknown /api/ URL in development would get
    # Django's HTML debug page instead of our JSON error.
    re_path(r"^api/", json_page_not_found),
]

# Unknown URLs and crashes outside DRF views also get JSON instead of HTML
# error pages (only used when DEBUG is False).
handler404 = "common.views.json_page_not_found"
handler500 = "common.views.json_server_error"
