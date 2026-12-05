"""
Project-wide error handling.

Every error returned by the API has the same JSON shape, so the React app
needs only one piece of code to display errors:

    {
        "error": {
            "code": "validation_error",
            "message": "Ensure this value is greater than 0.",
            "details": {"amount": ["Ensure this value is greater than 0."]}
        }
    }

* ``code``    - stable, machine-readable identifier the frontend can check.
* ``message`` - human-readable text that is safe to show to end users.
* ``details`` - optional extra data, e.g. errors for each form field.

Internal details (stack traces, SQL, upstream API responses) are written to
the server log and never sent to the client.
"""

import logging
import math

from django.core.exceptions import PermissionDenied
from django.db import DatabaseError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.views import set_rollback

logger = logging.getLogger(__name__)

GENERIC_SERVER_ERROR_MESSAGE = "An unexpected error occurred. Please try again later."


class ApplicationError(Exception):
    """
    Base class for *expected* failures raised by our own code, mainly the
    service layer (e.g. "the exchange-rate provider timed out").

    Services raise these and never build HTTP responses themselves; the
    exception handler below turns them into API responses. Each subclass
    declares a status code, a stable error code and a user-safe message.
    """

    status_code = status.HTTP_400_BAD_REQUEST
    code = "application_error"
    default_message = "The request could not be completed."

    def __init__(self, message=None, *, details=None):
        self.message = message or self.default_message
        self.details = details or {}
        super().__init__(self.message)


def error_payload(code, message, details=None):
    """Build the standard error body: {"error": {"code", "message", "details"?}}."""
    error = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {"error": error}


def api_exception_handler(exc, context):
    """
    DRF exception handler (configured in settings.REST_FRAMEWORK).

    DRF calls this for any exception raised inside an API view. It always
    returns a Response, so the client never receives an HTML error page.
    """
    view_name = type(context.get("view")).__name__ if context.get("view") else "unknown view"

    # 1. Expected errors from our own code.
    if isinstance(exc, ApplicationError):
        set_rollback()
        response = Response(
            error_payload(exc.code, exc.message, exc.details),
            status=exc.status_code,
        )
        # "Try again in N seconds": the standard header, for any HTTP client.
        retry_after = exc.details.get("retry_after")
        if retry_after:
            response["Retry-After"] = str(retry_after)
        return response

    # 2. Django's own 404/403 exceptions. Their messages can mention internal
    #    model names ("No ConversionHistory matches..."), so use DRF's
    #    generic defaults instead.
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied()

    # 3. DRF exceptions: validation errors, 404, 405, 429 (throttling), etc.
    #    DRF's default handler keeps useful headers such as Retry-After;
    #    we only replace the body with our standard shape.
    if isinstance(exc, exceptions.APIException):
        response = drf_exception_handler(exc, context)
        response.data = _format_api_exception(exc)
        return response

    # 4. Database failures: log the details, return a generic message.
    if isinstance(exc, DatabaseError):
        # exc_info=exc attaches the full traceback to the log record.
        logger.error("Database error in %s", view_name, exc_info=exc)
        set_rollback()
        return Response(
            error_payload(
                "database_error",
                "The service is temporarily unavailable. Please try again later.",
            ),
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    # 5. Anything else is a bug. Log the full traceback, hide it from users.
    logger.error("Unhandled exception in %s", view_name, exc_info=exc)
    set_rollback()
    return Response(
        error_payload("server_error", GENERIC_SERVER_ERROR_MESSAGE),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def _format_api_exception(exc):
    """Convert a DRF APIException into our standard error body."""
    if isinstance(exc, exceptions.ValidationError):
        details = exc.detail
        if isinstance(details, list):
            # Errors not tied to one field, e.g. raised from Serializer.validate().
            details = {"non_field_errors": details}
        message = _first_message(details) or "Invalid input."
        return error_payload("validation_error", message, details)

    if isinstance(exc, exceptions.Throttled):
        # DRF's own text ("Request was throttled. Expected available in 42
        # seconds.") is replaced with plainer words. DRF has already set the
        # Retry-After header; retry_after repeats it in the body, which the
        # browser can always read (custom headers need CORS exposure).
        if exc.wait is None:
            return error_payload("throttled", "Too many requests. Please wait a moment and try again.")
        seconds = max(1, math.ceil(exc.wait))
        return error_payload(
            "throttled",
            f"Too many requests. Please wait {seconds} seconds and try again.",
            {"retry_after": seconds},
        )

    if isinstance(exc, exceptions.ParseError):
        # DRF's message includes parser internals ("Expecting value: line 1 column 11").
        return error_payload("parse_error", "The request body is not valid JSON.")

    # Other DRF exceptions carry a single message with a code attached,
    # e.g. "Not found." / "not_found", or "Method \"POST\" not allowed." /
    # "method_not_allowed".
    code = exc.get_codes()
    if not isinstance(code, str):
        code = exc.default_code
    return error_payload(code, str(exc.detail))


def _first_message(detail):
    """Return the first error message found in a nested dict/list of errors."""
    if isinstance(detail, dict):
        for value in detail.values():
            message = _first_message(value)
            if message:
                return message
        return None
    if isinstance(detail, list):
        for item in detail:
            message = _first_message(item)
            if message:
                return message
        return None
    return str(detail) if detail else None
