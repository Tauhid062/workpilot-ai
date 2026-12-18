"""One error shape for the whole API:

    {"error": {"code": "validation_error", "message": "...", "details": {...}}}
"""
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.views import exception_handler


class ServiceError(exceptions.APIException):
    """Raised by service functions for a business-rule violation."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "business_rule"
    default_detail = "This action is not allowed."

    def __init__(self, message=None, code=None, status_code=None):
        super().__init__(message or self.default_detail, code or self.default_code)
        if status_code:
            self.status_code = status_code


def _first_message(detail):
    if isinstance(detail, list) and detail:
        return _first_message(detail[0])
    if isinstance(detail, dict) and detail:
        key, value = next(iter(detail.items()))
        msg = _first_message(value)
        return msg if key in ("non_field_errors", "detail") else f"{key}: {msg}"
    return str(detail)


def api_exception_handler(exc, context):
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, exceptions.ValidationError):
        code = "validation_error"
        details = response.data
        message = _first_message(response.data)
    else:
        codes = exc.get_codes() if hasattr(exc, "get_codes") else "error"
        code = codes if isinstance(codes, str) else "error"
        details = None
        message = _first_message(response.data)

    payload = {"error": {"code": code, "message": message}}
    if details is not None:
        payload["error"]["details"] = details
    response.data = payload
    return response


# --- schema helpers ---------------------------------------------------------
from rest_framework import serializers as _s  # noqa: E402


class DetailSerializer(_s.Serializer):
    detail = _s.CharField()


class ErrorSerializer(_s.Serializer):
    error = _s.DictField()
