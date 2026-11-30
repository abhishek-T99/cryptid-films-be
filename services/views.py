"""Eight routes, one collection.

Unpaginated deliberately: eight rows is the whole catalogue of services and
the frontend renders them grouped by bucket, so an envelope would force the
caller to unwrap for no benefit. `/api/movies/` is the one paginated endpoint
in this project.
"""

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets

from services.models import ServiceOffering
from services.serializers import ServiceOfferingSerializer


@extend_schema_view(
    list=extend_schema(
        tags=["services"],
        summary="List service offerings",
        description="All published offerings in authored order, grouped by bucket.",
        parameters=[
            OpenApiParameter(
                name="bucket",
                description="Filter by presentation bucket.",
                enum=["production", "post"],
            )
        ],
    ),
    retrieve=extend_schema(tags=["services"], summary="One service offering"),
)
class ServiceOfferingViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ServiceOfferingSerializer
    lookup_field = "slug"
    # Explicit: eight rows never need an envelope.
    pagination_class = None
    ordering_fields = ["position", "label"]
    search_fields = ["label", "summary", "body"]

    def get_queryset(self):
        queryset = (
            ServiceOffering.objects.live().select_related("bucket", "hero")
        )
        bucket = self.request.query_params.get("bucket")
        if bucket:
            queryset = queryset.filter(bucket__key=bucket)
        return queryset
