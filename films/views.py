"""One endpoint behind nine React routes.

The facets are QUERY PARAMS, not paths:

    /movies                 -> no filter
    /movies/features        -> ?film_format=feature
    /movies/shorts          -> ?film_format=short
    /movies/documentaries   -> ?film_format=documentary
    /movies/series          -> ?film_format=series
    /movies/development     -> ?stage=development
    /movies/in-production   -> ?stage=in_production
    /movies/now-showing     -> ?now_showing=true
    /movies/archive         -> no filter, ?ordering=-release_year
    /movies/{slug}          -> the detail route

Three hand-rolled conditions rather than django-filter: three parameters do
not justify a lockfile entry, and a hand-rolled `get_queryset` cannot
accidentally expose a field as a public filter the way a loosely configured
FilterSet can.

WHY `film_format` AND NOT `format`: DRF reserves `format` as its content
negotiation override (REST_FRAMEWORK.URL_FORMAT_OVERRIDE), so
`?format=documentary` is read as a request for a renderer called
"documentary" and 404s before the view ever runs. `/api/schema/?format=json`
and the browsable API both depend on that behaviour, so the filter is renamed
rather than the framework reconfigured. The RESPONSE field is still `format`
— only the query parameter moves.
"""

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from films.models import HomeRail, Movie
from films.serializers import (
    HomeSerializer,
    MovieDetailSerializer,
    MovieListSerializer,
)

TRUTHY = {"true", "1", "yes"}


@extend_schema_view(
    list=extend_schema(
        tags=["films"],
        summary="List films",
        description=(
            "The whole catalogue, filtered by any combination of the three axes. "
            "They are independent: a film can be in production AND now showing."
        ),
        parameters=[
            OpenApiParameter(
                name="film_format",
                description=(
                    "Filter by format. Named film_format, not format: DRF "
                    "reserves `format` for content negotiation."
                ),
                enum=[c[0] for c in Movie.Format.choices],
            ),
            OpenApiParameter(
                name="stage",
                description="Filter by production stage.",
                enum=[c[0] for c in Movie.Stage.choices],
            ),
            OpenApiParameter(
                name="now_showing",
                description="Only films currently in cinemas or streaming.",
                type=bool,
            ),
        ],
    ),
    retrieve=extend_schema(
        tags=["films"],
        summary="One film",
        description="Full record including synopsis, runtime and stills.",
    ),
)
class MovieViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only: the catalogue is edited in the admin, never over the API."""

    lookup_field = "slug"
    serializer_class = MovieListSerializer

    # EXPLICIT and restrictive. Left unset, the project's global OrderingFilter
    # exposes every serializer field as a public sort key — including ones
    # with no index, which is a cheap way to make the database work hard from
    # an unauthenticated query string.
    ordering_fields = ["release_year", "title", "position"]
    ordering = ["position", "-release_year", "title"]
    search_fields = ["title", "logline", "synopsis"]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return MovieDetailSerializer
        return MovieListSerializer

    def get_queryset(self):
        queryset = (
            Movie.objects.live()
            .select_related("poster")
            .prefetch_related("stills__asset")
        )

        # The detail payload reads three more tables, and reads videos TWICE -
        # clips and trailers are the same relation partitioned in Python.
        # Prefetched here and only for retrieve: a 30-card grid has no use for
        # anyone's credit roll, and without this the credits block is an N+1.
        if self.action == "retrieve":
            queryset = queryset.prefetch_related("credits", "accolades", "videos")

        params = self.request.query_params

        film_format = params.get("film_format")
        if film_format:
            queryset = queryset.filter(format=film_format)

        stage = params.get("stage")
        if stage:
            queryset = queryset.filter(production_stage=stage)

        now_showing = params.get("now_showing")
        if now_showing is not None:
            queryset = queryset.filter(is_now_showing=now_showing.lower() in TRUTHY)

        return queryset


class HomeView(APIView):
    """Everything the landing page renders, in one request.

    Unenveloped, like every endpoint here except `/api/movies/`. The hero reel
    and the rails are both editor-controlled: a film joins the carousel with a
    checkbox, and the rows are `HomeRail` records.
    """

    permission_classes = [AllowAny]
    pagination_class = None
    filter_backends = []

    @extend_schema(
        tags=["films"],
        summary="Homepage",
        description=(
            "The hero carousel and the horizontal rails beneath it. One request "
            "rather than one per row, because every row reads the same catalogue."
        ),
        responses={200: HomeSerializer},
    )
    def get(self, request):
        hero = (
            Movie.objects.live()
            .filter(is_hero=True)
            .select_related("poster", "backdrop")
            .order_by("hero_position", "-release_year", "title")
        )
        rails = HomeRail.objects.live().all()

        data = HomeSerializer(
            {"hero": hero, "rails": rails}, context={"request": request}
        ).data
        return Response(data)
