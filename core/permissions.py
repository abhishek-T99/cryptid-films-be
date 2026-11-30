"""CSRF enforcement that stays inside DRF's renderer pipeline."""

from rest_framework import permissions
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied


class CsrfProtected(permissions.BasePermission):
    """Require a valid CSRF token on unsafe methods, for anonymous requests too.

    Two things make this necessary rather than reaching for Django's
    `csrf_protect`:

    1. `APIView.as_view()` is csrf_exempt (rest_framework/views.py), so the
       middleware never runs for a DRF view.
    2. `SessionAuthentication.authenticate()` returns None for an anonymous
       request and therefore never reaches its own `enforce_csrf()`. The check
       only fires for already-authenticated sessions — which is exactly the
       case a public contact form is not.

    And `csrf_protect` itself is the wrong tool: CSRF_FAILURE_VIEW renders
    HTML outside DRF's renderer pipeline, reproducing the very JSON.parse
    crash that core/exceptions.py exists to prevent.
    """

    message = "CSRF verification failed."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True

        reason = SessionAuthentication().enforce_csrf(request)
        # enforce_csrf raises on failure and returns None on success; the
        # explicit raise below is belt-and-braces for a future DRF that
        # returns a reason instead.
        if reason:
            raise PermissionDenied(self.message)
        return True
