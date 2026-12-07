"""The roster behind /about/team, and one route per profile.

Unpaginated deliberately, like services: a studio roster is the whole list
and the frontend renders it grouped by department, so an envelope would force
the caller to unwrap for no benefit. `/api/movies/` is the one paginated
endpoint in this project.
"""

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets

from people.models import Person
from people.serializers import PersonCardSerializer, PersonDetailSerializer


@extend_schema_view(
    list=extend_schema(
        tags=["people"],
        summary="List the studio roster",
        description=(
            "All published people in authored order. The team page groups "
            "them by department client-side, using the same vocabulary a "
            "film's credit roll uses."
        ),
        parameters=[
            OpenApiParameter(
                name="department",
                description="Filter to a single department.",
                enum=[value for value, _ in Person.Department.choices],
            )
        ],
    ),
    retrieve=extend_schema(tags=["people"], summary="One person's profile"),
)
class PersonViewSet(viewsets.ReadOnlyModelViewSet):
    lookup_field = "slug"
    # Explicit: a roster never needs an envelope.
    pagination_class = None
    ordering_fields = ["position", "name"]
    search_fields = ["name", "role", "bio"]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return PersonDetailSerializer
        return PersonCardSerializer

    def get_queryset(self):
        queryset = Person.objects.live().select_related("photo")

        # The detail payload reads two more tables, and the filmography walks
        # from credits to their films. Prefetched here and ONLY for retrieve:
        # a roster grid has no use for anyone's awards.
        if self.action == "retrieve":
            queryset = queryset.prefetch_related(
                "achievements", "credits__movie"
            )

        department = self.request.query_params.get("department")
        if department:
            queryset = queryset.filter(department=department)
        return queryset
