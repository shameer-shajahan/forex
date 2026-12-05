"""
API views. Each view only: (1) validates input with a serializer,
(2) calls a service function, (3) returns a serialized response.
"""

from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import ConversionHistory
from .serializers import (
    ConversionHistorySerializer,
    ConvertRequestSerializer,
    CurrencyPairSerializer,
    CurrencySerializer,
    ExchangeRateSerializer,
    MajorPairSerializer,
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

    Paginated conversion history, newest first, optionally filtered by currency.
    """

    serializer_class = ConversionHistorySerializer

    def get_queryset(self):
        queryset = ConversionHistory.objects.all()
        for field in ("from_currency", "to_currency"):
            value = self.request.query_params.get(field, "").strip().upper()
            if value:
                queryset = queryset.filter(**{field: value})
        return queryset


class ConversionHistoryDetailView(generics.RetrieveDestroyAPIView):
    """GET / DELETE /api/history/<id>/"""

    queryset = ConversionHistory.objects.all()
    serializer_class = ConversionHistorySerializer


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
