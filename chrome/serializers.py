"""The two frozen payloads.

These serializers are the contract. Every field name and nesting level here is
already consumed by a shipped component, so a rename is a frontend break, not
a refactor. The field-to-payload-key map, which is not obvious from the models:

    slug | key        -> id
    url                -> href        (SocialLink; Footer.jsx reads item.href)
    href_override      -> href
    label_override     -> label       (LegalLink)
    absent NavFeature  -> featured: null
    blank badge        -> key omitted entirely
"""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from assets.serializers import AssetRefSerializer, AssetSerializer


class BrandSerializer(serializers.Serializer):
    """navigation.brand, duplicated verbatim into the footer payload."""

    logo = serializers.SerializerMethodField()
    name = serializers.CharField(source="brand_name")
    suffix = serializers.CharField(source="brand_suffix")
    href = serializers.CharField(source="brand_href")

    @extend_schema_field(AssetSerializer)
    def get_logo(self, obj):
        return AssetSerializer(obj.brand_logo, context=self.context).data


class CtaSerializer(serializers.Serializer):
    label = serializers.CharField(source="cta_label")
    href = serializers.CharField(source="cta_href")


class NavLinkSerializer(serializers.Serializer):
    id = serializers.CharField(source="key")
    label = serializers.CharField()
    href = serializers.CharField()
    description = serializers.CharField()


class NavGroupSerializer(serializers.Serializer):
    id = serializers.CharField(source="key")
    title = serializers.CharField()
    links = NavLinkSerializer(many=True)


class NavFeatureSerializer(serializers.Serializer):
    eyebrow = serializers.CharField()
    title = serializers.CharField()
    meta = serializers.CharField()
    href = serializers.CharField()
    # Exactly {src, alt}: MegaPanel.jsx hardcodes the dimensions, so emitting
    # width/height here would add keys the component never reads.
    image = serializers.SerializerMethodField()

    @extend_schema_field(AssetRefSerializer)
    def get_image(self, obj):
        return AssetRefSerializer(obj.image, context=self.context).data


class NavItemSerializer(serializers.Serializer):
    # MobileMenu.jsx puts this in aria-controls, so it has to be DOM-id-safe.
    id = serializers.CharField(source="slug")
    label = serializers.CharField()
    href = serializers.CharField()
    description = serializers.CharField()
    groups = NavGroupSerializer(many=True)
    featured = serializers.SerializerMethodField()

    @extend_schema_field(NavFeatureSerializer(allow_null=True))
    def get_featured(self, obj):
        """Null, not an empty object.

        MegaPanel.jsx branches its three-column vs two-column grid on this
        being falsy, so the absence of a row has to survive serialization.
        """
        feature = getattr(obj, "featured", None)
        if feature is None:
            return None
        return NavFeatureSerializer(feature, context=self.context).data


class NavigationSerializer(serializers.Serializer):
    """GET /api/navigation/ — a flat object, no envelope, no pagination."""

    brand = serializers.SerializerMethodField()
    cta = serializers.SerializerMethodField()
    menu = serializers.SerializerMethodField()

    @extend_schema_field(BrandSerializer)
    def get_brand(self, obj):
        return BrandSerializer(obj, context=self.context).data

    @extend_schema_field(CtaSerializer)
    def get_cta(self, obj):
        return CtaSerializer(obj, context=self.context).data

    @extend_schema_field(NavItemSerializer(many=True))
    def get_menu(self, obj):
        return NavItemSerializer(
            self.context["menu"], many=True, context=self.context
        ).data


class PromoLinkSerializer(serializers.Serializer):
    label = serializers.CharField(source="promo_link_label")
    href = serializers.CharField(source="promo_link_href")


class PromoSerializer(serializers.Serializer):
    eyebrow = serializers.CharField(source="promo_eyebrow")
    title = serializers.CharField(source="promo_title")
    link = serializers.SerializerMethodField()

    @extend_schema_field(PromoLinkSerializer)
    def get_link(self, obj):
        return PromoLinkSerializer(obj, context=self.context).data


class StudioSerializer(serializers.Serializer):
    name = serializers.CharField(source="studio_name")
    blurb = serializers.CharField(source="studio_blurb")
    address = serializers.SerializerMethodField()
    email = serializers.EmailField(source="studio_email")
    # Non-null by contract: Footer.jsx calls .replace() on it to build a tel:
    # href, and a null would be a TypeError in the browser.
    phone = serializers.CharField(source="studio_phone")

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_address(self, obj):
        """Plain strings, not objects — Footer.jsx maps over them directly."""
        return [line.text for line in obj.address_lines.all()]


class FooterLinkSerializer(serializers.Serializer):
    id = serializers.CharField(source="key")
    label = serializers.CharField()
    href = serializers.CharField()

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # OMITTED when blank, not null or "": Footer.jsx renders the pill on
        # `link.badge &&`, and the shipped payload has the key on one link.
        if instance.badge:
            data["badge"] = instance.badge
        return data


class FooterColumnSerializer(serializers.Serializer):
    id = serializers.CharField(source="key")
    title = serializers.CharField()
    links = FooterLinkSerializer(many=True)


class SocialLinkSerializer(serializers.Serializer):
    id = serializers.CharField(source="key")
    label = serializers.CharField()
    handle = serializers.CharField()
    href = serializers.CharField(source="url")
    icon = serializers.CharField()


class LegalLinkSerializer(serializers.Serializer):
    id = serializers.CharField(source="key")
    label = serializers.CharField()
    href = serializers.CharField()


class FooterSerializer(serializers.Serializer):
    """GET /api/footer/.

    Carries `brand` additively. Footer.jsx imports it from the navigation
    module today; duplicating four fields removes a cross-endpoint render
    dependency, and a JS destructure ignores the extra key.
    """

    brand = serializers.SerializerMethodField()
    promo = serializers.SerializerMethodField()
    columns = serializers.SerializerMethodField()
    social = serializers.SerializerMethodField()
    socialTitle = serializers.CharField(source="social_title")
    studio = serializers.SerializerMethodField()
    legal = serializers.SerializerMethodField()

    @extend_schema_field(BrandSerializer)
    def get_brand(self, obj):
        return BrandSerializer(obj, context=self.context).data

    @extend_schema_field(PromoSerializer)
    def get_promo(self, obj):
        return PromoSerializer(obj, context=self.context).data

    @extend_schema_field(FooterColumnSerializer(many=True))
    def get_columns(self, obj):
        return FooterColumnSerializer(
            self.context["columns"], many=True, context=self.context
        ).data

    @extend_schema_field(SocialLinkSerializer(many=True))
    def get_social(self, obj):
        return SocialLinkSerializer(
            self.context["social"], many=True, context=self.context
        ).data

    @extend_schema_field(StudioSerializer)
    def get_studio(self, obj):
        return StudioSerializer(obj, context=self.context).data

    @extend_schema_field(LegalLinkSerializer(many=True))
    def get_legal(self, obj):
        return LegalLinkSerializer(
            self.context["legal"], many=True, context=self.context
        ).data


class StudioLocationSerializer(serializers.Serializer):
    """What the Visit page needs, and nothing the footer already carries.

    Served from /api/studio/ rather than bolted onto /api/footer/, because
    that payload is pinned by a deep-equality contract: a new key there would
    fail the gate on every page. Address, email and phone are repeated here
    so the page needs one request rather than two.
    """

    name = serializers.CharField(source="studio_name")
    address = serializers.SerializerMethodField()
    email = serializers.EmailField(source="studio_email")
    phone = serializers.CharField(source="studio_phone")
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)
    map_zoom = serializers.IntegerField()
    has_map = serializers.BooleanField(read_only=True)
    opening_hours = serializers.SerializerMethodField()
    directions = serializers.CharField()
    directions_url = serializers.SerializerMethodField()

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_address(self, obj):
        return [line.text for line in obj.address_lines.all()]

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_opening_hours(self, obj):
        """One entry per line, blanks dropped — the page renders a list."""
        return [line.strip() for line in obj.opening_hours.splitlines() if line.strip()]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_directions_url(self, obj):
        """A link out for turn-by-turn, built here so the page never has to
        assemble a third-party URL from parts."""
        if not obj.has_map:
            return None
        return f"https://www.openstreetmap.org/?mlat={obj.latitude}&mlon={obj.longitude}#map={obj.map_zoom}/{obj.latitude}/{obj.longitude}"
