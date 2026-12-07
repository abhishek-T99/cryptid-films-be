"""Root URL configuration.

Everything the React frontend talks to lives under `/api/`. Domain apps add
themselves to `api_urlpatterns` below as they are created.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from core.exceptions import api_not_found

# Django's own error views, used once DEBUG is off. Both return JSON, because
# the only client of this project parses every response body as JSON.
handler404 = "core.exceptions.not_found"
handler500 = "core.exceptions.server_error"

api_urlpatterns = [
    path("", include("core.urls")),
    path("", include("chrome.urls")),
    path("", include("pages.urls")),
    path("", include("films.urls")),
    path("", include("people.urls")),
    path("", include("services.urls")),
    path("", include("contact.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include((api_urlpatterns, "api"))),
    # The OpenAPI schema, and the two UIs that render it. Open locally,
    # admin-only once DEBUG is off — see SPECTACULAR_SETTINGS.
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
]

if settings.DEBUG:
    # In production the media directory is served by the web server, not Django.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += [path("api-auth/", include("rest_framework.urls"))]

# Catch-all for unmatched /api/ URLs. This must be appended LAST, after every
# real route including the DEBUG-only ones above, or it would shadow them.
#
# handler404 alone is not enough: while DEBUG is on, Django routes Http404 to
# technical_404_response and renders HTML. Since .env sets DJANGO_DEBUG=True,
# every API 404 would be HTML for the whole of development — and the frontend
# parses every body as JSON. A real view matching the URL is JSON under both
# DEBUG states, which is why this is a route rather than only a handler.
urlpatterns += [re_path(r"^api/.*$", api_not_found)]
