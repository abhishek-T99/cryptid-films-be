from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from assets.serializers import AssetSerializer
from services.models import ServiceBucket, ServiceOffering


class ServiceBucketSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="key")

    class Meta:
        model = ServiceBucket
        fields = ["id", "title"]


class ServiceOfferingSerializer(serializers.ModelSerializer):
    path = serializers.CharField(read_only=True)
    bucket = ServiceBucketSerializer(read_only=True)
    hero = serializers.SerializerMethodField()

    class Meta:
        model = ServiceOffering
        fields = ["slug", "path", "label", "summary", "body", "bucket", "hero"]

    @extend_schema_field(AssetSerializer(allow_null=True))
    def get_hero(self, obj):
        if not obj.hero:
            return None
        return AssetSerializer(obj.hero, context=self.context).data
