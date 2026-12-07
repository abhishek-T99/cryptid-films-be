from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from assets.serializers import AssetSerializer
from films.models import Accolade, Credit, HomeRail, Movie, MovieStill, MovieVideo


class MovieStillSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()

    class Meta:
        model = MovieStill
        fields = ["image", "caption"]

    @extend_schema_field(AssetSerializer)
    def get_image(self, obj):
        return AssetSerializer(obj.asset, context=self.context).data


class MovieListSerializer(serializers.ModelSerializer):
    """One card in a grid. Deliberately lighter than the detail payload."""

    path = serializers.CharField(read_only=True)
    meta = serializers.CharField(source="meta_line", read_only=True)
    poster = serializers.SerializerMethodField()
    # The machine values stay exactly as they are: tests pin `format` to
    # "feature" and HeroCarousel branches on production_stage === 'completed'.
    # These are additive, for the places that PRINT the value rather than
    # compare it — the detail page was rendering "in_production", underscore
    # and all, to the public.
    format_label = serializers.CharField(source="get_format_display", read_only=True)
    stage_label = serializers.CharField(
        source="get_production_stage_display", read_only=True
    )

    class Meta:
        model = Movie
        fields = [
            "slug",
            "path",
            "title",
            "format",
            "production_stage",
            "format_label",
            "stage_label",
            "is_now_showing",
            "release_year",
            "release_window",
            "meta",
            "logline",
            "poster",
        ]

    @extend_schema_field(AssetSerializer(allow_null=True))
    def get_poster(self, obj):
        if not obj.poster:
            return None
        return AssetSerializer(obj.poster, context=self.context).data


class CreditEntrySerializer(serializers.ModelSerializer):
    """One line of a credit roll, linked to the roster where possible.

    `name` is the DISPLAY name — the linked person's, so renaming someone on
    the roster renames them in every credit roll at once, and the typed
    string otherwise. `path` is present only when that person has a profile
    worth clicking into, so the page never renders a link to an empty page.
    """

    name = serializers.CharField(source="display_name", read_only=True)
    path = serializers.SerializerMethodField()

    class Meta:
        model = Credit
        fields = ["role", "name", "path"]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_path(self, obj):
        if obj.person_id and obj.person.has_profile:
            return obj.person.path
        return None


class AccoladeSerializer(serializers.ModelSerializer):
    outcome_label = serializers.CharField(source="get_outcome_display", read_only=True)

    class Meta:
        model = Accolade
        fields = ["body", "award", "category", "year", "outcome", "outcome_label"]


class MovieVideoSerializer(serializers.ModelSerializer):
    """What the page may frame, never what the editor typed.

    `url` is deliberately NOT in `fields`. The frontend drops `embed_url`
    straight into an <iframe src>, and the only reason that is safe is that
    this value was rebuilt by the model from a parsed provider and id rather
    than echoed back from the database. Serialising the raw URL alongside it
    would hand a future component the unsafe one by mistake.
    """

    embed_url = serializers.CharField(read_only=True)
    provider = serializers.SerializerMethodField()
    title = serializers.SerializerMethodField()
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = MovieVideo
        fields = ["kind", "kind_label", "title", "provider", "embed_url"]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_provider(self, obj):
        return obj.parsed[0]

    @extend_schema_field(serializers.CharField())
    def get_title(self, obj):
        # An untitled trailer still needs a heading on the page.
        return obj.title or obj.get_kind_display()


class MovieDetailSerializer(MovieListSerializer):
    stills = MovieStillSerializer(many=True, read_only=True)
    technical = serializers.SerializerMethodField()
    credits = serializers.SerializerMethodField()
    accolades = serializers.SerializerMethodField()
    # `stills` IS the Clips rail. The key keeps the model's word and the page
    # prints the studio's one; see MovieStill for why both exist.
    trailers = MovieVideoSerializer(many=True, source="videos", read_only=True)

    class Meta(MovieListSerializer.Meta):
        fields = MovieListSerializer.Meta.fields + [
            "synopsis",
            "runtime_minutes",
            "technical",
            "credits",
            "accolades",
            "stills",
            "trailers",
        ]

    # Label and order in ONE place. The specs are stored as named columns, so
    # the alternative was for the page to carry its own copy of these strings
    # and drift from the admin the first time one is reworded.
    TECHNICAL_FIELDS = [
        ("runtime_minutes", "Runtime"),
        ("language", "Language"),
        ("aspect_ratio", "Aspect ratio"),
        ("shooting_format", "Shooting format"),
        ("sound_format", "Sound"),
        ("colour", "Colour"),
    ]

    @extend_schema_field(
        serializers.ListField(child=serializers.DictField(child=serializers.CharField()))
    )
    def get_technical(self, obj):
        """Non-blank specs only, as label/value pairs.

        Emitting the blanks and letting the page skip them would work, but it
        puts the "is this worth showing" rule in two places. An empty list
        here means the section renders nothing, with no guard to forget.
        """
        rows = []
        for field, label in self.TECHNICAL_FIELDS:
            value = getattr(obj, field, None)
            if value in (None, ""):
                continue
            if field == "runtime_minutes":
                value = f"{value} min"
            rows.append({"label": label, "value": str(value)})
        return rows

    @extend_schema_field(
        serializers.ListField(child=serializers.DictField())
    )
    def get_credits(self, obj):
        """Grouped by department, in the order Credit.Department declares.

        Not `values().annotate()` or a second query: `credits` is prefetched
        by the viewset, so this groups in Python and costs nothing extra.
        An empty department is absent rather than present-and-empty.
        """
        order = [choice.value for choice in Credit.Department]
        labels = dict(Credit.Department.choices)
        buckets = {}
        for credit in obj.credits.all():
            buckets.setdefault(credit.department, []).append(credit)

        return [
            {
                "department": department,
                "label": labels[department],
                "entries": CreditEntrySerializer(buckets[department], many=True).data,
            }
            for department in order
            if department in buckets
        ]

    @extend_schema_field(AccoladeSerializer(many=True))
    def get_accolades(self, obj):
        """Wins, then nominations, then selections; editor order within each."""
        ranked = sorted(
            obj.accolades.all(),
            key=lambda a: (Accolade.OUTCOME_RANK.get(a.outcome, 99), a.position, a.pk),
        )
        return AccoladeSerializer(ranked, many=True).data


class HeroSlideSerializer(MovieListSerializer):
    """A full-bleed turn in the homepage carousel.

    Carries `backdrop` — the WIDE still — separately from `poster`, because
    the hero is letterboxed and cropping card art to 21:9 loses a third of its
    height. `backdrop` falls back to the poster when nobody has uploaded one.
    """

    backdrop = serializers.SerializerMethodField()

    class Meta(MovieListSerializer.Meta):
        fields = MovieListSerializer.Meta.fields + ["backdrop", "synopsis"]

    @extend_schema_field(AssetSerializer(allow_null=True))
    def get_backdrop(self, obj):
        image = obj.hero_image
        if not image:
            return None
        return AssetSerializer(image, context=self.context).data


class HomeRailSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="key")
    films = serializers.SerializerMethodField()

    class Meta:
        model = HomeRail
        fields = ["id", "title", "subtitle", "href", "films"]

    @extend_schema_field(MovieListSerializer(many=True))
    def get_films(self, obj):
        return MovieListSerializer(
            obj.queryset(), many=True, context=self.context
        ).data


class HomeSerializer(serializers.Serializer):
    """GET /api/home/ — the whole landing page in one request.

    One call rather than five: the hero and every rail come from the same
    catalogue, and a homepage that fires a request per row spends its first
    second rendering empty boxes.
    """

    hero = HeroSlideSerializer(many=True)
    rails = HomeRailSerializer(many=True)
