"""
API views. Each view only: (1) validates input with a serializer,
(2) calls a service function, (3) returns a serialized response.
"""

from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import ConversionHistory, OfficeSettings
from .serializers import (
    ConversionHistorySerializer,
    ConvertRequestSerializer,
    CurrencyPairSerializer,
    CurrencySerializer,
    ExchangeRateSerializer,
    HistoryQuerySerializer,
    HistorySummarySerializer,
    MajorPairSerializer,
    OfficeSettingsSerializer,
    RateHistoryQuerySerializer,
    RateHistorySerializer,
)


def _pair_from_query(request, **extra):
    """
    Map ?from=USD&to=AED onto the serializer's field names. Missing parameters
    are left out, so the error says "This field is required."
    """
    data = {
        "from_currency": request.query_params.get("from"),
        "to_currency": request.query_params.get("to"),
        **extra,
    }
    return {key: value for key, value in data.items() if value is not None}


class CurrencyListView(generics.ListAPIView):
    """GET /api/currencies/: all active currencies (not paginated; used for dropdowns)."""

    serializer_class = CurrencySerializer
    pagination_class = None

    def get_queryset(self):
        return services.get_active_currencies()


class ExchangeRateView(APIView):
    """GET /api/rates/?from=USD&to=AED: the current rate for one pair."""

    throttle_scope = "upstream"

    def get(self, request):
        query = CurrencyPairSerializer(data=_pair_from_query(request))
        query.is_valid(raise_exception=True)
        quote = services.get_exchange_rate(**query.validated_data)
        return Response(ExchangeRateSerializer(quote).data)


class ConvertView(APIView):
    """POST /api/convert/: convert an amount and save it to the history."""

    throttle_scope = "upstream"

    def post(self, request):
        payload = ConvertRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        record = services.convert_currency(**payload.validated_data)
        return Response(ConversionHistorySerializer(record).data, status=status.HTTP_201_CREATED)


class ConversionHistoryListView(generics.ListAPIView):
    """
    GET /api/history/?page=1&page_size=10&from_currency=USD&to_currency=AED
                     &date_from=2026-12-01&date_to=2026-12-06&tz=Asia/Kolkata

    Paginated conversion history, newest first, optionally filtered by
    currency and by date. Besides the usual page fields, the response has a
    "summary" for *all* matching conversions (not just this page): the number
    of transactions and, per currency, the cash received (in), the cash
    given (out) and the office profit.
    """

    serializer_class = ConversionHistorySerializer

    def get_queryset(self):
        query = HistoryQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return services.filter_history(**query.validated_data)

    def list(self, request, *args, **kwargs):
        history = self.get_queryset()
        page = self.paginate_queryset(history)
        response = self.get_paginated_response(self.get_serializer(page, many=True).data)
        response.data["summary"] = HistorySummarySerializer(services.summarize_history(history)).data
        return response


class ConversionHistoryDetailView(generics.RetrieveDestroyAPIView):
    """GET / DELETE /api/history/<id>/"""

    queryset = ConversionHistory.objects.all()
    serializer_class = ConversionHistorySerializer


class OfficeSettingsView(generics.RetrieveUpdateAPIView):
    """
    GET /api/settings/                              {"margin_percent": "1.50", "updated_at": ...}
    PUT /api/settings/  {"margin_percent": "1.5"}   change the margin for new conversions
    """

    serializer_class = OfficeSettingsSerializer

    def get_object(self):
        return OfficeSettings.load()


class RateHistoryView(APIView):
    """GET /api/rates/history/?from=EUR&to=USD&days=30: daily rates for a chart."""

    throttle_scope = "upstream"

    def get(self, request):
        query = RateHistoryQuerySerializer(
            data=_pair_from_query(request, days=request.query_params.get("days", 30))
        )
        query.is_valid(raise_exception=True)
        history = services.get_rate_history(**query.validated_data)
        return Response(RateHistorySerializer(history).data)


class MajorPairsView(APIView):
    """GET /api/market/majors/: the seven major pairs with daily change and 2-week trend."""

    throttle_scope = "upstream"

    def get(self, request):
        pairs = services.get_major_pairs()
        return Response(MajorPairSerializer(pairs, many=True).data)
