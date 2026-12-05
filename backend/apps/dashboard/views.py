"""Dashboard statistics API view."""

from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import DashboardSerializer
from .services import get_dashboard_stats


class DashboardView(APIView):
    """
    GET /api/dashboard/

    Conversion totals, most used currencies and pairs, recent activity and the
    latest retrieved rates. Reads only our own database (never calls the
    rate provider), so it keeps working even when the provider is down.
    """

    def get(self, request):
        return Response(DashboardSerializer(get_dashboard_stats()).data)
