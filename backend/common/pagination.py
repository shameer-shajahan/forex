"""Pagination used by every list endpoint (configured in settings.REST_FRAMEWORK)."""

from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """
    ?page=2&page_size=25

    Response: {"count": 120, "next": "...", "previous": "...", "results": [...]}
    """

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
