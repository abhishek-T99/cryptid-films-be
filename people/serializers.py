from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from assets.serializers import AssetSerializer
from core.models import OUTCOME_RANK
from people.models import Achievement, Person


class AchievementSerializer(serializers.ModelSerializer):
    outcome_label = serializers.CharField(source="get_outcome_display", read_only=True)

    class Meta:
        model = Achievement
        fields = ["body", "award", "category", "year", "outcome", "outcome_label"]


class PersonCardSerializer(serializers.ModelSerializer):
    """One tile in the team grid."""

    path = serializers.CharField(read_only=True)
    has_profile = serializers.BooleanField(read_only=True)
    photo = serializers.SerializerMethodField()
    department_label = serializers.CharField(
        source="get_department_display", read_only=True
    )

    class Meta:
        model = Person
        fields = [
            "slug",
            "path",
            "name",
            "role",
            "department",
            "department_label",
            "photo",
            "has_profile",
        ]

    @extend_schema_field(AssetSerializer(allow_null=True))
    def get_photo(self, obj):
        if not obj.photo:
            return None
        return AssetSerializer(obj.photo, context=self.context).data


class PersonDetailSerializer(PersonCardSerializer):
    achievements = serializers.SerializerMethodField()
    filmography = serializers.SerializerMethodField()

    class Meta(PersonCardSerializer.Meta):
        fields = PersonCardSerializer.Meta.fields + [
            "bio",
            "achievements",
            "filmography",
        ]

    @extend_schema_field(AchievementSerializer(many=True))
    def get_achievements(self, obj):
        """Wins, then nominations, then selections; editor order within each."""
        ranked = sorted(
            obj.achievements.all(),
            key=lambda a: (OUTCOME_RANK.get(a.outcome, 99), a.position, a.pk),
        )
        return AchievementSerializer(ranked, many=True).data

    @extend_schema_field(
        serializers.ListField(child=serializers.DictField(child=serializers.CharField()))
    )
    def get_filmography(self, obj):
        """Every published film this person is credited on.

        Derived from the credit rolls rather than typed again here — which is
        the whole reason Credit carries a person FK. An unpublished film is
        excluded: the roster must not leak a title the catalogue is hiding.
        """
        # One row per FILM, not per credit: someone who both wrote and
        # directed a film worked on one film, and listing the title twice
        # reads as two jobs on a CV rather than one.
        by_film = {}
        for credit in obj.credits.all():
            movie = credit.movie
            if not movie.is_published:
                continue
            row = by_film.setdefault(
                movie.slug,
                {
                    "title": movie.title,
                    "path": movie.path,
                    "roles": [],
                    "year": str(movie.release_year) if movie.release_year else "",
                },
            )
            if credit.role not in row["roles"]:
                row["roles"].append(credit.role)

        rows = [{**r, "role": ", ".join(r.pop("roles"))} for r in by_film.values()]
        # Newest first, undated last — a filmography reads most-recent-first.
        rows.sort(key=lambda r: (r["year"] != "", r["year"], r["title"]), reverse=True)
        return rows
