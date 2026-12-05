"""
Tests for project-level plumbing: health check, JSON error pages and the
API exception handler.

Run:  python manage.py test common
"""

from unittest import mock

from django.db import OperationalError
from django.http import Http404
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework import exceptions, serializers
from rest_framework.test import APIClient

from common.exceptions import ApplicationError, api_exception_handler


class HealthCheckTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_returns_ok_when_database_is_reachable(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "ok"})

    def test_returns_503_without_leaking_details_when_database_is_down(self):
        with (
            mock.patch("common.views.connection") as fake_connection,
            self.assertLogs("common.views", level="ERROR"),
            self.assertLogs("django.request", level="ERROR"),
        ):
            fake_connection.cursor.side_effect = OperationalError("connection refused on 5432")
            response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "error", "database": "unavailable"})
        self.assertNotIn("5432", response.content.decode())

    def test_other_http_methods_get_the_standard_error_shape(self):
        response = self.client.post("/api/health/")

        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json()["error"]["code"], "method_not_allowed")


class JsonErrorPageTests(TestCase):
    def test_unknown_url_returns_json_404(self):
        response = self.client.get("/api/this-does-not-exist/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(
            response.json(),
            {"error": {"code": "not_found", "message": "The requested resource was not found."}},
        )

    @override_settings(DEBUG=True)
    def test_unknown_api_url_is_json_even_in_debug_mode(self):
        # With DEBUG on, Django would normally answer with its HTML debug page.
        response = self.client.get("/api/this-does-not-exist/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")


class ApiExceptionHandlerTests(SimpleTestCase):
    """Unit tests: call the handler directly with different exceptions."""

    def handle(self, exc):
        return api_exception_handler(exc, {"view": None})

    def test_validation_error_lists_field_errors_and_uses_first_as_message(self):
        response = self.handle(
            serializers.ValidationError({"amount": ["Ensure this value is greater than 0."]})
        )

        self.assertEqual(response.status_code, 400)
        error = response.data["error"]
        self.assertEqual(error["code"], "validation_error")
        self.assertEqual(error["message"], "Ensure this value is greater than 0.")
        self.assertEqual(error["details"], {"amount": ["Ensure this value is greater than 0."]})

    def test_non_field_validation_errors_are_grouped(self):
        response = self.handle(serializers.ValidationError("Currencies must differ."))

        self.assertEqual(
            response.data["error"]["details"],
            {"non_field_errors": ["Currencies must differ."]},
        )

    def test_application_error_uses_its_own_status_code_and_message(self):
        class ProviderDown(ApplicationError):
            status_code = 503
            code = "upstream_unavailable"
            default_message = "The exchange-rate provider is unavailable."

        response = self.handle(ProviderDown())

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.data,
            {
                "error": {
                    "code": "upstream_unavailable",
                    "message": "The exchange-rate provider is unavailable.",
                }
            },
        )

    def test_django_404_message_is_replaced_with_generic_text(self):
        response = self.handle(Http404("No ConversionHistory matches the given query."))

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data, {"error": {"code": "not_found", "message": "Not found."}})

    def test_throttling_keeps_retry_after_header(self):
        response = self.handle(exceptions.Throttled(wait=29.2))

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "30")
        self.assertEqual(
            response.data["error"],
            {
                "code": "throttled",
                "message": "Too many requests. Please wait 30 seconds and try again.",
                "details": {"retry_after": 30},
            },
        )

    def test_throttling_without_a_known_wait(self):
        response = self.handle(exceptions.Throttled())

        self.assertEqual(response.status_code, 429)
        self.assertNotIn("details", response.data["error"])

    def test_parse_error_hides_parser_internals(self):
        response = self.handle(exceptions.ParseError("JSON parse error - Expecting value: line 1 column 11"))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data, {"error": {"code": "parse_error", "message": "The request body is not valid JSON."}}
        )

    def test_application_error_with_retry_after_sets_the_header(self):
        class Busy(ApplicationError):
            status_code = 503
            code = "busy"

        response = self.handle(Busy(details={"retry_after": 12}))

        self.assertEqual(response["Retry-After"], "12")
        self.assertEqual(response.data["error"]["details"], {"retry_after": 12})

    def test_database_error_is_logged_but_not_exposed(self):
        with self.assertLogs("common.exceptions", level="ERROR") as logs:
            response = self.handle(OperationalError("password authentication failed for user"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["error"]["code"], "database_error")
        self.assertNotIn("password", str(response.data))
        # The real cause is kept in the server log for developers.
        self.assertIsInstance(logs.records[0].exc_info[1], OperationalError)

    def test_unexpected_exception_returns_generic_500(self):
        with self.assertLogs("common.exceptions", level="ERROR"):
            response = self.handle(KeyError("internal_secret_detail"))

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.data["error"]["code"], "server_error")
        self.assertNotIn("internal_secret_detail", str(response.data))
