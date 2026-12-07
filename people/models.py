"""The people behind the work — 1 of the 39 routes, plus the team index.

/about/team stays a Page: it owns the heading and the intro copy, exactly as
/movies and /services do for their catalogues. This app owns the roster
underneath it and the per-person route /about/team/{slug}.

That split is the Services promotion precedent, applied again: a collection
is promoted out of a flat copy page WITHOUT taking the page's copy with it,
so the route walk and the chrome contract both pass unchanged.
"""

from django.db import models

from core.models import AwardOutcome, OrderedModel, PublishableModel, TimeStampedModel


class Person(TimeStampedModel, PublishableModel, OrderedModel):
    """One member of the studio.

    THE PROFILE RULE IS DERIVED, NOT A CHECKBOX. A person is clickable from
    the team grid exactly when they have a bio to read. A flag would let an
    editor tick "has a page" on someone with nothing written, and the click
    would land on a photo, a job title and silence — so the only thing that
    can create a profile page is writing one.
    """

    class Department(models.TextChoices):
        # Deliberately the same vocabulary as films.Credit.Department, and in
        # the same order: a person's department on the team page and their
        # department in a credit roll are the same fact, and two sets of words
        # for it would read as two different facts.
        DIRECTING = "directing", "Directing"
        WRITING = "writing", "Writing"
        PRODUCING = "producing", "Producing"
        CAMERA = "camera", "Camera"
        EDITORIAL = "editorial", "Editorial"
        SOUND = "sound", "Sound"
        MUSIC = "music", "Music"
        CAST = "cast", "Cast"
        OTHER = "other", "Other"

    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=160)
    role = models.CharField(
        max_length=120,
        help_text='Their designation, e.g. "Director of Photography".',
    )
    department = models.CharField(
        max_length=20, choices=Department.choices, default=Department.OTHER
    )
    photo = models.ForeignKey(
        "assets.Asset",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text="Portrait, roughly 4:5. Shown in the team grid and on their page.",
    )
    bio = models.TextField(
        blank=True,
        default="",
        help_text=(
            "Markdown. WRITING THIS IS WHAT GIVES THEM A PAGE — leave it "
            "empty and they appear in the grid without a link, which is the "
            "right answer for crew nobody has written about yet."
        ),
    )

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "people"

    def __str__(self):
        return f"{self.name} — {self.role}"

    @property
    def has_profile(self):
        """Whether the grid should link this person at all."""
        return bool(self.bio.strip())

    @property
    def path(self):
        return f"/about/team/{self.slug}"


class Achievement(OrderedModel):
    """An award, a nomination or a selection, earned by a person.

    The same shape as films.Accolade, reading from the same outcome enum in
    core — a Best Director win is the same kind of fact whether it is listed
    under the film or under the director, and the page renders them alike.
    """

    person = models.ForeignKey(
        Person, on_delete=models.CASCADE, related_name="achievements"
    )
    body = models.CharField(
        max_length=160,
        help_text='The festival or awarding body, e.g. "Nepal National Film Awards"',
    )
    award = models.CharField(
        max_length=160, blank=True, default="", help_text='e.g. "Best Director"'
    )
    category = models.CharField(max_length=160, blank=True, default="")
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    outcome = models.CharField(
        max_length=12, choices=AwardOutcome.choices, default=AwardOutcome.SELECTED
    )

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return f"{self.get_outcome_display()} - {self.body}"
