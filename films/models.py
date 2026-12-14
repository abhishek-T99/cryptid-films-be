"""The film catalogue — nine of the 39 routes, from one collection.

THE CENTRAL DECISION: the eight segments under /movies are TWO independent
axes, not one status enum.

    format           features · shorts · documentaries · series
    production_stage development · in-production
    is_now_showing   now-showing
    (no predicate)   archive

A single enum cannot express "we are shooting the next one while the last is
still in cinemas" — `in_production` and `now_showing` would be mutually
exclusive values of the same field. For a working studio that is the normal
case, not an edge case, so the axes are separate fields and a test pins one
film in both states at once.

`/movies/archive` is NOT a field and NOT a filter. It is the unfiltered
queryset ordered by release year: navigation.js describes /movies as
"Everything we have made" and /movies/archive as "Everything since 2014" —
the same set, differently sorted.
"""

from urllib.parse import parse_qs, urlparse

from django.core.exceptions import ValidationError
from django.db import models

from core.models import (
    OUTCOME_RANK,
    AwardOutcome,
    OrderedModel,
    PublishableModel,
    TimeStampedModel,
)


class Movie(TimeStampedModel, PublishableModel, OrderedModel):
    class Format(models.TextChoices):
        FEATURE = "feature", "Feature"
        SHORT = "short", "Short"
        DOCUMENTARY = "documentary", "Documentary"
        SERIES = "series", "Series"

    class Stage(models.TextChoices):
        DEVELOPMENT = "development", "In development"
        IN_PRODUCTION = "in_production", "In production"
        COMPLETED = "completed", "Completed"

    slug = models.SlugField(max_length=120, unique=True)
    title = models.CharField(max_length=255)

    # --- the three axes ---
    format = models.CharField(
        max_length=20, choices=Format.choices, default=Format.FEATURE, db_index=True
    )
    production_stage = models.CharField(
        max_length=20, choices=Stage.choices, default=Stage.DEVELOPMENT, db_index=True
    )
    # Independent of stage on purpose — see the module docstring.
    is_now_showing = models.BooleanField(
        default=False,
        db_index=True,
        help_text="In cinemas or streaming now. Independent of production stage.",
    )

    release_year = models.PositiveSmallIntegerField(null=True, blank=True, db_index=True)
    release_window = models.CharField(
        max_length=60,
        blank=True,
        default="",
        help_text='Authored, e.g. "Winter 2027". Shown beside the format in the menu card.',
    )

    logline = models.CharField(
        max_length=255, blank=True, default="", help_text="One sentence."
    )
    synopsis = models.TextField(blank=True, default="")

    poster = models.ForeignKey(
        "assets.Asset",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text="Card art. Shown in grids and rails, roughly 2:3.",
    )
    # A separate, WIDER image. The homepage hero is full-bleed and letterboxed
    # — cropping a 2:3 card to 21:9 throws away more than two-thirds of its
    # height and puts the subject's head outside the frame. The portrait card
    # makes this worse than it was at 16:10, not better.
    backdrop = models.ForeignKey(
        "assets.Asset",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text="Wide still for the homepage hero, roughly 21:9. Falls back to the poster.",
    )
    runtime_minutes = models.PositiveSmallIntegerField(null=True, blank=True)

    # --- Technical specs ----------------------------------------------------
    # Named columns rather than editor-authored key/value rows. The trade is
    # explicit: a spec nobody anticipated needs a migration, but in exchange
    # every film describes the same things in the same words, and the labels
    # live in one place instead of being retyped per film. All blank by
    # default - the serializer drops the empty ones, so a documentary that
    # knows its camera but not its sound format shows one row, not two.
    aspect_ratio = models.CharField(
        max_length=32, blank=True, default="", help_text='e.g. "2.39:1"'
    )
    sound_format = models.CharField(
        max_length=64, blank=True, default="", help_text='e.g. "Dolby Atmos"'
    )
    colour = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text='e.g. "HDR10", "Black and white"',
    )
    language = models.CharField(
        max_length=120, blank=True, default="", help_text='e.g. "Nepali, English"'
    )
    shooting_format = models.CharField(
        max_length=120, blank=True, default="", help_text='e.g. "ARRI Alexa 35, 4.6K"'
    )

    # Which films take a turn in the homepage hero reel, and in what order.
    is_hero = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Show this film in the homepage hero carousel.",
    )
    hero_position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "-release_year", "title"]

    def __str__(self):
        return self.title

    @property
    def meta_line(self):
        """The "Feature · Winter 2027" line the mega-menu card shows.

        Composed rather than stored, so an editor cannot drift it out of sync
        with the fields it summarises.
        """
        parts = [self.get_format_display()]
        window = self.release_window or (
            str(self.release_year) if self.release_year else ""
        )
        if window:
            parts.append(window)
        return " · ".join(parts)

    @property
    def path(self):
        return f"/movies/{self.slug}"

    @property
    def hero_image(self):
        """The wide still, or the card art if nobody has uploaded one yet."""
        return self.backdrop or self.poster


class Credit(OrderedModel):
    """One line of the credit roll.

    `name` is free text AND `person` is an optional FK, and both are load
    bearing. The free-text name means an editor can credit a grip without
    first creating a roster entry for them; the FK means anyone who does have
    a profile is linked to it rather than re-typed, which is the drift
    BACKEND_PLAN deferred this model to avoid.

    `display_name` is what the page prints: the linked person's name when
    there is one, so renaming someone on the roster renames them in every
    credit roll at once, and the typed string otherwise.
    """

    class Department(models.TextChoices):
        # Declaration order IS the render order - the serializer groups by
        # this enum and emits the groups in the order written here, so a
        # film reads like a credit roll rather than alphabetically.
        CAST = "cast", "Cast"
        DIRECTING = "directing", "Directing"
        WRITING = "writing", "Writing"
        PRODUCING = "producing", "Producing"
        CAMERA = "camera", "Camera"
        EDITORIAL = "editorial", "Editorial"
        SOUND = "sound", "Sound"
        MUSIC = "music", "Music"
        OTHER = "other", "Other"

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="credits")
    department = models.CharField(
        max_length=20, choices=Department.choices, default=Department.OTHER
    )
    role = models.CharField(max_length=120, help_text='e.g. "Director of Photography"')
    name = models.CharField(
        max_length=160,
        blank=True,
        default="",
        help_text="Leave blank when a roster person is linked below.",
    )
    person = models.ForeignKey(
        "people.Person",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="credits",
        help_text=(
            "Link to the roster where one exists — the credit then follows "
            "their name and links to their page. Leave empty and type a name "
            "for crew who have no profile."
        ),
    )

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return f"{self.role}: {self.display_name}"

    @property
    def display_name(self):
        """The roster name when linked, the typed one otherwise."""
        return self.person.name if self.person_id else self.name

    def clean(self):
        super().clean()
        if not self.person_id and not self.name.strip():
            raise ValidationError(
                {"name": "Type a name, or link a person from the roster."}
            )


class Accolade(OrderedModel):
    """An award, a nomination, or a festival selection."""

    # Both read from core, so a film's accolades and a person's achievements
    # cannot drift into two vocabularies for the same fact.
    Outcome = AwardOutcome
    OUTCOME_RANK = OUTCOME_RANK

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="accolades")
    body = models.CharField(
        max_length=160,
        help_text='The festival or awarding body, e.g. "Sundance Film Festival"',
    )
    award = models.CharField(
        max_length=160, blank=True, default="", help_text='e.g. "Grand Jury Prize"'
    )
    category = models.CharField(
        max_length=160, blank=True, default="", help_text='e.g. "Documentary"'
    )
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    outcome = models.CharField(
        max_length=12, choices=AwardOutcome.choices, default=AwardOutcome.SELECTED
    )

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return f"{self.get_outcome_display()} - {self.body}"


class MovieVideo(OrderedModel):
    """A trailer or teaser, embedded from YouTube or Vimeo.

    Only marketing cuts live here. "Clips" on the film page are STILLS - see
    MovieStill - because that is what the studio actually has to hand. This
    model carried `clip` and `behind_the_scenes` kinds briefly; they were
    removed rather than left in, because two different things called a clip
    is a question every editor would have had to ask once.

    THE URL IS NEVER EMBEDDED AS TYPED. The page renders this inside an
    <iframe>, so handing an editor a free URL field and framing whatever they
    paste would make the CMS an embedding vector for any origin. `clean()`
    parses the link down to a provider and an id, and `embed_url` rebuilds it
    against a host chosen HERE - so the only thing the frontend can ever frame
    is a URL this model constructed.

    Embeds rather than uploads, deliberately: the deployment is a single server behind
    a reverse proxy with no transcoding and no adaptive bitrate, and a 1080p
    trailer is 100-200MB of bandwidth this project has nowhere to put.
    """

    class Kind(models.TextChoices):
        TRAILER = "trailer", "Trailer"
        TEASER = "teaser", "Teaser"

    YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
    VIMEO_HOSTS = {"vimeo.com", "www.vimeo.com", "player.vimeo.com"}

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="videos")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.TRAILER)
    title = models.CharField(
        max_length=160,
        blank=True,
        default="",
        help_text='Defaults to the kind, e.g. "Trailer".',
    )
    url = models.URLField(
        max_length=300,
        help_text="A YouTube or Vimeo link. Anything else is rejected - the page embeds this.",
    )

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return self.title or self.get_kind_display()

    @property
    def parsed(self):
        """(provider, video_id), or (None, None) if this is not embeddable."""
        try:
            parts = urlparse(self.url)
        except ValueError:
            return None, None
        host = (parts.hostname or "").lower()

        if host in self.YOUTUBE_HOSTS:
            segments = [s for s in parts.path.split("/") if s]
            if host == "youtu.be":
                video_id = segments[0] if segments else ""
            elif segments and segments[0] in {"embed", "v", "shorts"}:
                video_id = segments[1] if len(segments) > 1 else ""
            else:
                video_id = (parse_qs(parts.query).get("v") or [""])[0]
            return ("youtube", video_id) if video_id else (None, None)

        if host in self.VIMEO_HOSTS:
            # /123456, /channels/staff/123456 and /video/123456 all end in the id.
            segments = [s for s in parts.path.split("/") if s]
            video_id = segments[-1] if segments and segments[-1].isdigit() else ""
            return ("vimeo", video_id) if video_id else (None, None)

        return None, None

    @property
    def embed_url(self):
        provider, video_id = self.parsed
        if provider == "youtube":
            # nocookie: nothing is set on the viewer until they press play.
            return f"https://www.youtube-nocookie.com/embed/{video_id}"
        if provider == "vimeo":
            return f"https://player.vimeo.com/video/{video_id}"
        return ""

    def clean(self):
        super().clean()
        provider, _ = self.parsed
        if not provider:
            raise ValidationError(
                {
                    "url": (
                        "Only YouTube and Vimeo links can be embedded. Paste the "
                        "watch or share URL, for example "
                        "https://www.youtube.com/watch?v=... or https://vimeo.com/..."
                    )
                }
            )

    def save(self, *args, **kwargs):
        # Validation belongs to the model, not only to the admin form: the
        # seed commands and the shell write here too, and an unembeddable row
        # would render an empty frame with nothing to explain it.
        self.full_clean(exclude=["position"])
        super().save(*args, **kwargs)


class MovieStill(OrderedModel):
    """An image from the film. The page calls these CLIPS.

    One word for the reader, one for the schema: "still" is the accurate
    domain term and is what the table has always been called, while "clip" is
    what the studio says and therefore what the CMS and the site print. The
    verbose names below are what makes the admin agree with the page — rename
    the model only if the synonym ever actually costs someone something.
    """

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="stills")
    asset = models.ForeignKey(
        "assets.Asset",
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Upload the image here. Shown in the Clips rail, cropped to 16:9.",
    )
    caption = models.CharField(max_length=255, blank=True, default="")

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]
        verbose_name = "clip"
        verbose_name_plural = "clips"

    def __str__(self):
        return f"{self.movie.title} still {self.position}"


class HomeRail(OrderedModel, PublishableModel):
    """One horizontal row of films on the homepage.

    A model rather than a hardcoded list so the studio can reorder the
    homepage, retitle a row or drop one for a season without a deploy. The
    SOURCE is a fixed enum, not a free-form query: every value maps to a
    filter the catalogue already supports and the eight `/movies/*` routes
    already expose, so a rail can never show something the site cannot link to.
    """

    class Source(models.TextChoices):
        NOW_SHOWING = "now_showing", "Now showing"
        IN_PRODUCTION = "in_production", "In production"
        DEVELOPMENT = "development", "In development"
        FEATURES = "feature", "Feature films"
        SHORTS = "short", "Short films"
        DOCUMENTARIES = "documentary", "Documentaries"
        SERIES = "series", "Episodic & series"
        LATEST = "latest", "Latest, any format"

    key = models.SlugField(max_length=60, unique=True)
    title = models.CharField(max_length=120)
    subtitle = models.CharField(max_length=255, blank=True, default="")
    source = models.CharField(max_length=20, choices=Source.choices)
    limit = models.PositiveSmallIntegerField(
        default=8, help_text="How many films to show before the 'see all' link."
    )
    href = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Where 'see all' goes, e.g. /movies/features.",
    )

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self):
        return self.title

    def queryset(self):
        """Resolve the source to real rows.

        Kept on the model rather than in the view so the admin can preview a
        rail's contents and the API cannot drift from what an editor sees.
        """
        films = Movie.objects.live().select_related("poster", "backdrop")

        if self.source == self.Source.NOW_SHOWING:
            films = films.filter(is_now_showing=True)
        elif self.source == self.Source.IN_PRODUCTION:
            films = films.filter(production_stage=Movie.Stage.IN_PRODUCTION)
        elif self.source == self.Source.DEVELOPMENT:
            films = films.filter(production_stage=Movie.Stage.DEVELOPMENT)
        elif self.source == self.Source.LATEST:
            films = films.order_by("-release_year", "title")
        else:
            # The four format values share their name with Movie.Format.
            films = films.filter(format=self.source)

        return films[: self.limit]
