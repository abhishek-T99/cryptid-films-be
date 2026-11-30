"""The universal route resolver.

Addressed by QUERY PARAM, not a path capture. `?path=/legal/privacy` rather
than `/api/pages/legal/privacy/`. Three reasons, all of which bite the capture
form and none of which bite this one:

1. Home would have to be requested as `/api/pages//`. nginx ships
   `merge_slashes on` by default and rewrites that to `/api/pages/`, which the
   capture regex does not match — so home would resolve through Vite's dev
   proxy (which does not merge slashes), pass every local and CI test, and
   404 only on the deployed box.
2. drf-spectacular renders a capture as one opaque string, and Swagger's
   "Try it out" percent-encodes the slashes inside it into a 404. The endpoint
   would be undemonstrable in its own docs.
3. The trailing-slash question stops mattering entirely.
"""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from pages.models import Page
from pages.serializers import PageSerializer


class PageDetailView(APIView):
    permission_classes = [AllowAny]
    pagination_class = None
    filter_backends = []

    @extend_schema(
        tags=["pages"],
        summary="Resolve a route to its page",
        description=(
            "Returns the page served at `path`. For an alias — /services/facilities "
            "is an alias of /about/facilities — the payload is the canonical page's "
            "content, with `canonical_path` naming where it really lives. The home "
            "page is `?path=/`."
        ),
        parameters=[
            OpenApiParameter(
                name="path",
                description="Route path exactly as the site uses it: leading slash, no trailing slash. '/' for home.",
                required=True,
                type=str,
            )
        ],
        responses={200: PageSerializer},
    )
    def get(self, request):
        path = request.query_params.get("path", "")
        if not path:
            path = "/"

        page = get_object_or_404(
            Page.objects.live().select_related("alias_of", "hero"), path=path
        )
        canonical = page.canonical

        data = PageSerializer(
            canonical,
            context={"request": request, "canonical_path": canonical.path},
        ).data
        # `path` is what was REQUESTED, so an alias reports the route the
        # client asked for while canonical_path names the real one.
        data["path"] = page.path
        return Response(data)
