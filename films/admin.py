from django.contrib import admin, messages

from core.widgets import ViewOnSiteMixin
from films.models import Accolade, Credit, HomeRail, Movie, MovieStill, MovieVideo

# What each slot is cut for, and how far out of shape a picture may be before
# the CMS says so. The frontend crops with `object-cover`, which never
# letterboxes and never warns — a 720x273 banner dropped in a 2:3 poster slot
# renders as a narrow vertical slice of its own middle, and the first anyone
# hears of it is the live page. 0.25 is loose on purpose: it passes anything
# a reasonable poster or still could be, and catches the genuinely wrong shape.
ASPECT_SLOTS = (
    ("poster", 2 / 3, "2:3 (portrait, like a printed one-sheet)"),
    ("backdrop", 21 / 9, "21:9 (wide, for the full-bleed hero)"),
)
ASPECT_TOLERANCE = 0.25


class MovieStillInline(admin.TabularInline):
    """The Clips rail. Images, uploaded through Asset."""

    model = MovieStill
    extra = 0
    fields = ("asset", "caption", "position")
    ordering = ("position", "pk")
    verbose_name_plural = "Clips (images from the film)"


class CreditInline(admin.TabularInline):
    model = Credit
    extra = 0
    fields = ("department", "role", "name", "position")
    ordering = ("position", "pk")
    verbose_name_plural = "Credits"


class AccoladeInline(admin.TabularInline):
    model = Accolade
    extra = 0
    fields = ("outcome", "body", "award", "category", "year", "position")
    ordering = ("position", "pk")
    verbose_name_plural = "Accolades"


class MovieVideoInline(admin.TabularInline):
    model = MovieVideo
    extra = 0
    fields = ("kind", "title", "url", "position")
    ordering = ("position", "pk")
    verbose_name_plural = "Trailer and teaser (YouTube or Vimeo)"


@admin.register(Movie)
class MovieAdmin(ViewOnSiteMixin, admin.ModelAdmin):
    list_display = (
        "title",
        "format",
        "production_stage",
        "is_now_showing",
        "release_year",
        "is_published",
        "position",
    )
    list_editable = ("is_now_showing", "position")
    list_filter = ("format", "production_stage", "is_now_showing", "is_hero", "is_published")
    search_fields = ("title", "slug", "logline", "synopsis")
    prepopulated_fields = {"slug": ("title",)}
    inlines = [MovieStillInline, MovieVideoInline, CreditInline, AccoladeInline]
    readonly_fields = ("meta_line", "created_at", "updated_at")

    fieldsets = (
        (None, {"fields": ("title", "slug", "is_published")}),
        (
            "Where it sits in the catalogue",
            {
                "fields": ("format", "production_stage", "is_now_showing"),
                "description": (
                    "These three are <strong>independent</strong>. A film can be "
                    "in production and in cinemas at the same time — that is why "
                    "<em>now showing</em> is its own switch rather than a value of "
                    "<em>production stage</em>."
                ),
            },
        ),
        (
            "Release",
            {
                "fields": ("release_year", "release_window", "meta_line"),
                "description": (
                    "<em>Meta line</em> is composed from the format and the release "
                    "window — it is what the mega-menu card shows, and it cannot "
                    "be typed by hand so it cannot drift."
                ),
            },
        ),
        (
            "Content",
            {
                "fields": ("logline", "synopsis", "poster", "backdrop", "runtime_minutes"),
                "description": (
                    "<em>Poster</em> is card art for grids and rails (~2:3, portrait). "
                    "<em>Backdrop</em> is the wide still the homepage hero uses "
                    "(~21:9) — leave it empty and the poster is used instead, "
                    "cropped."
                ),
            },
        ),
        (
            "Homepage hero",
            {
                "fields": ("is_hero", "hero_position"),
                "description": (
                    "Tick <em>is hero</em> to give this film a turn in the "
                    "homepage carousel. <em>Hero position</em> orders the reel."
                ),
            },
        ),
        (
            "Technical",
            {
                "fields": (
                    "aspect_ratio",
                    "shooting_format",
                    "sound_format",
                    "colour",
                    "language",
                ),
                "classes": ("collapse",),
                "description": (
                    "Shown on the film page as a list. Every one of these is "
                    "optional, and a blank field is left out rather than "
                    "printed empty - so fill in what is known and leave the "
                    "rest alone."
                ),
            },
        ),
        ("Advanced", {"fields": ("position", "created_at", "updated_at"), "classes": ("collapse",)}),
    )

    @admin.display(description="Meta line (composed)")
    def meta_line(self, obj):
        return obj.meta_line or "—"

    def save_model(self, request, obj, form, change):
        """Save, then flag artwork whose shape the card will have to crop.

        A warning, never a ValidationError: the picture an editor has to hand
        is sometimes the only one there is, and refusing the save would leave
        the film with no art at all. Telling them what will happen lets them
        decide.
        """
        super().save_model(request, obj, form, change)

        for field, ideal, described in ASPECT_SLOTS:
            asset = getattr(obj, field, None)
            if not asset or not asset.width or not asset.height:
                continue

            actual = asset.width / asset.height
            if abs(actual - ideal) / ideal <= ASPECT_TOLERANCE:
                continue

            kept = min(actual, ideal) / max(actual, ideal)
            self.message_user(
                request,
                f"The {field} “{asset}” is {asset.width}×{asset.height} "
                f"({actual:.2f}:1). That slot is cut for {described}, so the "
                f"card will crop to about {kept:.0%} of this image and centre "
                f"what is left. Replace it if the subject sits off-centre.",
                level=messages.WARNING,
            )


@admin.register(HomeRail)
class HomeRailAdmin(admin.ModelAdmin):
    """The horizontal rows on the homepage.

    `source` is a fixed list rather than a free query: every value maps to a
    filter the catalogue already supports, so a rail can never show something
    the site has no route for.
    """

    list_display = ("title", "key", "source", "limit", "film_count", "is_published", "position")
    list_editable = ("position", "limit")
    list_filter = ("source", "is_published")
    prepopulated_fields = {"key": ("title",)}

    @admin.display(description="Films right now")
    def film_count(self, obj):
        return len(obj.queryset())
