from django.apps import AppConfig


class DashboardConfig(AppConfig):
    """Read-only statistics built from the converter app's data (owns no models)."""

    name = "apps.dashboard"
    label = "dashboard"
    verbose_name = "Dashboard"
