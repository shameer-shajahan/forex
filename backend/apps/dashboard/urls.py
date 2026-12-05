"""URL routes for the dashboard app (mounted under /api/dashboard/)."""

from django.urls import path

from .views import DashboardView

app_name = "dashboard"

urlpatterns = [
    path("", DashboardView.as_view(), name="dashboard"),
]
