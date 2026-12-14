"""The two chrome endpoints.

Bare `APIView`, deliberately not a generic: a generic still attaches the
project's global OrderingFilter and SearchFilter even with
`pagination_class = None`, and these payloads are flat objects that must not
grow `count`/`results` keys or accept `?ordering=`.
"""

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import condition
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from chrome.models import (
    FooterColumn,
    LegalLink,
    NavItem,
    SiteSettings,
    SocialLink,
)
from chrome.serializers import FooterSerializer, NavigationSerializer, StudioLocationSerializer


def chrome_etag(request, *args, **kwargs):
    """Weak-ish validator derived from a counter, not from the payload.

    Hashing the rendered body would mean building it to find out whether it
    was needed. A single integer bumped by a signal on every chrome write is
    cheaper and just as correct.
    """
    version = (
        SiteSettings.objects.filter(pk=1).values_list("version", flat=True).first()
    )
    return f'"chrome-{version}"' if version is not None else None


class ChromeView(APIView):
    """Shared policy for both payloads."""

    permission_classes = [AllowAny]
    # Flat objects, not collections.
    pagination_class = None
    filter_backends = []

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        # Revalidate every time rather than serving a stale nav for an hour.
        # `private` because the csrftoken cookie rides along with it.
        response["Cache-Control"] = "private, no-cache"
        return response


# Decorator order is load-bearing and pinned by a test.
#
# `ensure_csrf_cookie` must be OUTERMOST so that the 304 produced by
# `condition()` still passes through it and carries Set-Cookie. With
# `condition()` outermost the revalidated response has no csrftoken, and a
# client whose cookie has expired can never obtain a new one from this
# endpoint — the contact form then fails with no visible cause.
#
# Class decorators apply bottom-up, so the one listed LAST here is innermost.
@method_decorator(ensure_csrf_cookie, name="dispatch")
@method_decorator(condition(etag_func=chrome_etag), name="dispatch")
class NavigationView(ChromeView):
    @extend_schema(
        tags=["chrome"],
        summary="Site navigation",
        description=(
            "Brand, primary call to action, and the full mega-menu tree. "
            "Returned as a flat object: there is exactly one navigation."
        ),
        responses={200: NavigationSerializer},
    )
    def get(self, request):
        settings_row = SiteSettings.objects.select_related("brand_logo").get(pk=1)
        menu = (
            # The featured card's image now resolves from either an explicit
            # override or the linked film's poster, so both paths are joined.
            NavItem.objects.select_related(
                "featured__image_override",
                "featured__movie__poster",
                "page",
            )
            .prefetch_related("groups__links__page")
            .all()
        )

        data = NavigationSerializer(
            settings_row, context={"request": request, "menu": menu}
        ).data
        return Response(data)


@method_decorator(ensure_csrf_cookie, name="dispatch")
@method_decorator(condition(etag_func=chrome_etag), name="dispatch")
class FooterView(ChromeView):
    @extend_schema(
        tags=["chrome"],
        summary="Site footer",
        description=(
            "Promo block, link columns, social links, studio details and legal "
            "links. Carries `brand` additively so the footer renders without a "
            "second request."
        ),
        responses={200: FooterSerializer},
    )
    def get(self, request):
        settings_row = (
            SiteSettings.objects.select_related("brand_logo")
            .prefetch_related("address_lines")
            .get(pk=1)
        )

        data = FooterSerializer(
            settings_row,
            context={
                "request": request,
                # `links__page` and `legal.page` are joined explicitly: every
                # link's href resolves through `href_override or page.path`,
                # so without these each row fetches its page one at a time.
                "columns": FooterColumn.objects.prefetch_related("links__page").all(),
                "social": SocialLink.objects.all(),
                "legal": LegalLink.objects.select_related("page").all(),
            },
        ).data
        return Response(data)


@extend_schema(
    tags=["chrome"],
    summary="Studio location",
    description=(
        "Where the studio is, for the Visit page: the address the footer "
        "also shows, plus coordinates, opening hours and directions. Kept "
        "off /api/footer/ because that payload is contract-frozen."
    ),
    responses={200: StudioLocationSerializer},
)
class StudioView(ChromeView):
    """Not part of the frozen chrome pair, so no ETag ceremony — this is read
    by one page rather than by every page."""

    def get(self, request):
        settings_row = SiteSettings.load()
        return Response(
            StudioLocationSerializer(settings_row, context={"request": request}).data
        )
