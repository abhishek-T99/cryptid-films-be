"""Two variants, deliberately — not one serializer with optional fields.

The frontend's two image shapes are genuinely different, and both are already
fixed by shipped components:

    navigation.js:16-21   brand.logo       {src, alt, width, height}
    navigation.js:110-113 featured.image   {src, alt}

MegaPanel.jsx hardcodes width=400 height=600 on the featured card, so
emitting dimensions there would add keys the component does not read — and
M2's contract gate compares payloads by equality. Two serializers make that
structurally correct instead of something the gate has to excuse.
"""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers


class AssetSrcMixin:
    """Resolve `src` to an absolute URL, or the frontend's own path.

    `build_absolute_uri` needs the request, which DRF puts in serializer
    context automatically for views but NOT when a serializer is instantiated
    directly. Falling back to the relative URL keeps that case working rather
    than raising.
    """

    @extend_schema_field(serializers.CharField())
    def get_src(self, obj):
        if not obj.file:
            # Verbatim, so the payload matches what the site ships today.
            return obj.src_fallback

        url = obj.file.url
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url


class AssetSerializer(AssetSrcMixin, serializers.Serializer):
    """Full shape: brand.logo, movie posters, page heroes."""

    src = serializers.SerializerMethodField()
    alt = serializers.CharField()
    width = serializers.IntegerField(allow_null=True)
    height = serializers.IntegerField(allow_null=True)


class AssetRefSerializer(AssetSrcMixin, serializers.Serializer):
    """Exactly two keys. Used only by NavFeature.image."""

    src = serializers.SerializerMethodField()
    alt = serializers.CharField()
