"""One flat table covering 19 of the 39 routes.

Flat on purpose: no PageBlock, no block registry, no query-spec in a
JSONField. The pages this site actually has are a home row, four section
roots, a handful of prose singletons and four legal documents — none of them
needs composable blocks, and a block spine would cost an editor every
per-field widget for flexibility nothing is asking for.
"""

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import models

from core.models import OrderedModel, PublishableModel, TimeStampedModel

# The eight segments under /movies that the frontend reserves for filtered
# views. A Page at any of these would shadow the film catalogue, and a Movie
# slugged like one would shadow the page — clean() rejects both directions.
RESERVED_MOVIE_SEGMENTS = {
    "features",
    "shorts",
    "documentaries",
    "series",
    "now-showing",
    "in-production",
    "development",
    "archive",
}


class Page(TimeStampedModel, PublishableModel, OrderedModel):
    class Kind(models.TextChoices):
        HOME = "home", "Home"
        SECTION = "section", "Section root"
        COLLECTION = "collection", "Collection copy (model deferred)"
        DOCUMENT = "document", "Informational page"
        LEGAL = "legal", "Legal document"

    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="children"
    )
    slug = models.SlugField(max_length=80, blank=True, default="")

    # Stored EXACTLY as the frontend emits it: leading slash, no trailing
    # slash, "/" for home. Deriving "movies/features/" instead of
    # "/movies/features" would break all 28 nav links and 16 footer links at
    # once, so a test pins this against the real hrefs.
    path = models.CharField(max_length=255, unique=True, db_index=True)

    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.DOCUMENT)
    title = models.CharField(max_length=255)
    intro = models.TextField(
        blank=True,
        default="",
        help_text="One or two sentences under the heading.",
    )
    body = models.TextField(
        blank=True,
        default="",
        help_text="Markdown. Rendered client-side with raw HTML disabled.",
    )
    hero = models.ForeignKey(
        "assets.Asset", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    effective_date = models.DateField(
        null=True,
        blank=True,
        help_text='The "last updated" line legal documents need.',
    )

    seo_title = models.CharField(max_length=255, blank=True, default="")
    seo_description = models.CharField(max_length=320, blank=True, default="")

    alias_of = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="aliases",
        help_text=(
            "Serve another page's content at this path. The response carries "
            "canonical_path so the client knows where the content really lives."
        ),
    )

    class Meta:
        ordering = ["position", "path"]

    def __str__(self):
        return f"{self.title} ({self.path})"

    def clean(self):
        """Path shape and cross-app slug collisions.

        Page-to-Page collisions are carried by `path`'s unique constraint at
        the database level. This carries Page-to-Movie, in both directions,
        which no constraint can express across apps.
        """
        errors = {}

        if not self.path.startswith("/"):
            errors["path"] = "Must start with a slash, e.g. /about/story."
        elif self.path != "/" and self.path.endswith("/"):
            errors["path"] = "Must not end with a slash, except for the home page '/'."
        elif "//" in self.path:
            errors["path"] = "Must not contain an empty segment."

        if self.alias_of_id and self.alias_of_id == self.pk:
            errors["alias_of"] = "A page cannot alias itself."

        if not errors:
            errors.update(self._check_movie_collision())

        if errors:
            raise ValidationError(errors)

    def _check_movie_collision(self):
        segments = [s for s in self.path.split("/") if s]
        if len(segments) != 2 or segments[0] != "movies":
            return {}

        slug = segments[1]
        if slug in RESERVED_MOVIE_SEGMENTS:
            return {
                "path": (
                    f"'/movies/{slug}' is a reserved filtered view of the film "
                    "catalogue and cannot be a page."
                )
            }

        # films does not exist until M4; absence is not an error.
        if not apps.is_installed("films"):
            return {}

        Movie = apps.get_model("films", "Movie")
        if Movie.objects.filter(slug=slug).exists():
            return {
                "path": f"A film already uses the slug '{slug}', so this path is taken."
            }
        return {}

    def save(self, *args, **kwargs):
        # full_clean here, NOT a bare ValidationError raised from save():
        # DRF's exception handler does not convert django.core ValidationError,
        # so that would surface as a 500 through the very JSON error contract
        # M0 exists to guarantee.
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def canonical(self):
        """The page whose content is served at this path."""
        return self.alias_of or self


# ---------------------------------------------------------------------------
# Proxies — admin changelists only, no extra tables
# ---------------------------------------------------------------------------
# One undifferentiated "Pages" list makes an editor hunt for the privacy
# policy among section roots and prose pages. These split the sidebar by the
# job being done; they add no columns and no queries.


class LegalDocument(Page):
    class Meta:
        proxy = True
        verbose_name = "Legal document"
        verbose_name_plural = "Legal documents"


class SectionRoot(Page):
    class Meta:
        proxy = True
        verbose_name = "Section root"
        verbose_name_plural = "Section roots"
