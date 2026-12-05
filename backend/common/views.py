"""Project-level views: a health check and JSON replacements for Django's HTML error pages."""

import logging

from django.db import DatabaseError, connection
from django.http import JsonResponse
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from common.exceptions import GENERIC_SERVER_ERROR_MESSAGE, error_payload

logger = logging.getLogger(__name__)


@api_view(["GET"])
def health_check(request):
    """
    GET /api/health/

    Reports whether the application is running and can reach PostgreSQL.
    Render calls this to decide whether a new deployment is healthy.

    200 -> {"status": "ok", "database": "ok"}
    503 -> {"status": "error", "database": "unavailable"}
    """
    try:
        # A real round trip to the database, not just "is a connection object open".
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        logger.exception("Health check failed: database unavailable")
        return Response(
            {"status": "error", "database": "unavailable"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response({"status": "ok", "database": "ok"})


def json_page_not_found(request, exception=None):
    """handler404: unknown URLs return JSON, not Django's HTML 404 page."""
    return JsonResponse(
        error_payload("not_found", "The requested resource was not found."),
        status=404,
    )


def json_server_error(request):
    """handler500: crashes outside DRF views return JSON, not an HTML page."""
    return JsonResponse(
        error_payload("server_error", GENERIC_SERVER_ERROR_MESSAGE),
        status=500,
    )
