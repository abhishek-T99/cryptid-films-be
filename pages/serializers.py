from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from assets.serializers import AssetSerializer
from pages.models import Page


class PageSerializer(serializers.ModelSerializer):
    """One page's content.

    `path` is the path REQUESTED; `canonical_path` is where the content
    actually lives. They differ only for an alias row, which is how
    /services/facilities serves /about/facilities without a redirect.
    """

    hero = serializers.SerializerMethodField()
    canonical_path = serializers.SerializerMethodField()

    class Meta:
        model = Page
        fields = [
            "path",
            "canonical_path",
            "kind",
            "title",
            "intro",
            "body",
            "hero",
            "effective_date",
            "seo_title",
            "seo_description",
        ]

    @extend_schema_field(AssetSerializer(allow_null=True))
    def get_hero(self, obj):
        if not obj.hero:
            return None
        return AssetSerializer(obj.hero, context=self.context).data

    @extend_schema_field(serializers.CharField())
    def get_canonical_path(self, obj):
        return self.context.get("canonical_path", obj.path)
