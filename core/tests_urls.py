"""Test-only URLconf.

`CsrfProtected` and the scoped throttle are behaviours of the request/response
cycle, so proving them needs a view behind a real URL — but those probes must
not exist in the deployed app. Tests that need them set
`ROOT_URLCONF = "core.tests_urls"` via override_settings.

The probes are inserted BEFORE config.urls' catch-all `^api/.*$`, which is
appended last and would otherwise shadow them.
"""

from django.urls import path
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from config.urls import urlpatterns as base_urlpatterns
from core.permissions import CsrfProtected


class CsrfProbeView(APIView):
    """Anonymous, unsafe, and CSRF-protected — the contact form's shape."""

    permission_classes = [AllowAny, CsrfProtected]

    def get(self, request):
        return Response({"ok": True})

    def post(self, request):
        return Response({"ok": True})


class ThrottleProbeView(APIView):
    """Carries a throttle_scope, which is what ScopedRateThrottle keys on."""

    permission_classes = [AllowAny]
    throttle_scope = "contact"

    def post(self, request):
        return Response({"ok": True})


urlpatterns = [
    path("api/__csrf_probe__/", CsrfProbeView.as_view()),
    path("api/__throttle_probe__/", ThrottleProbeView.as_view()),
    *base_urlpatterns,
]
