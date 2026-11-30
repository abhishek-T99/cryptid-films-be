"""Every response under /api/ is JSON, including the error ones.

`src/lib/api.js` on the frontend parses every response body as JSON. An HTML
error page — Django's debug 404, a 500 traceback — throws a SyntaxError that
bypasses the ApiError path entirely, so the client sees a crash instead of a
status code. This module is the server half of that contract; the frontend
carries a try/catch for the bodies the server does not control (a proxy error
page, a gateway timeout).
"""

from django.http import JsonResponse
from rest_framework.views import exception_handler as drf_exception_handler


def json_exception_handler(exc, context):
    """DRF exception handler that guarantees a JSON body.

    Delegates to DRF first so status codes, auth challenge headers and
    validation payloads are unchanged — the existing 401/403/405 assertions in
    core/tests.py depend on that. Only the shape of the body is normalised.
    """
    response = drf_exception_handler(exc, context)

    if response is None:
        # Not a DRF exception. Returning None lets it propagate to Django's
        # own handler, which the urlconf has pointed at JSON views below.
        return None

    detail = response.data
    if isinstance(detail, dict) and "detail" in detail and len(detail) == 1:
        # Already the canonical {"detail": "..."} shape.
        return response

    # Validation errors and other dict/list payloads keep their structure under
    # an explicit key, so the client can always look in the same place.
    response.data = {"detail": _summarise(detail), "errors": detail}
    return response


def _summarise(detail):
    """A single human-readable string for a structured error payload."""
    if isinstance(detail, dict):
        for value in detail.values():
            return _summarise(value)
    if isinstance(detail, (list, tuple)) and detail:
        return _summarise(detail[0])
    return str(detail)


def api_not_found(request, *args, **kwargs):
    """Catch-all for unmatched /api/ URLs.

    This exists because `handler404` is bypassed entirely while DEBUG is on —
    Django routes Http404 to `technical_404_response`, which renders HTML. The
    project's own .env sets DJANGO_DEBUG=True, so without a real view matching
    the URL, every API 404 would be HTML for the whole of development.
    """
    return JsonResponse(
        {"detail": "Not found.", "path": request.path},
        status=404,
    )


def not_found(request, exception=None):
    """handler404 — unmatched URLs outside /api/, with DEBUG off."""
    return JsonResponse({"detail": "Not found.", "path": request.path}, status=404)


def server_error(request):
    """handler500 — must not touch the database or render a template."""
    return JsonResponse({"detail": "Server error."}, status=500)
