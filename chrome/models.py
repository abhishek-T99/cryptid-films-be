"""The two frozen payloads, from editable rows.

Normalised into eleven small tables rather than one JSON blob, because the
shipped components fix the navigation at exactly three levels — item, group,
link — and MegaPanel.jsx cannot render a fourth. The flexibility a blob would
buy is flexibility the frontend physically cannot use, and it would cost the
admin every per-field widget and validator.

LINK TARGETS ARE HYBRID: a nullable `page` FK plus an `href_override` string,
and the serializer emits `href_override or page.path`. The FKs arrived in M3
as their own AddField migration — they could not be declared in 0001 because
ForeignKey('pages.Page') while that app is absent fails `makemigrations` with
fields.E300, and nullability does not help. M4 adds NavFeature.movie the same
way.

The override wins over the FK deliberately: it is how an editor points a link
somewhere the Page table does not cover (an external URL, a route owned by
films or services) without the link breaking.
"""

from django.core.exceptions import ValidationError
from django.db import models

from core.models import OrderedModel, TimeStampedModel

# The six names SocialIcon.jsx defines. An icon outside this set renders
# nothing at all — the component returns null for an unknown name — so it is
# constrained here rather than discovered as a blank space on the site.
SOCIAL_ICONS = [
    ("instagram", "Instagram"),
    ("youtube", "YouTube"),
    ("vimeo", "Vimeo"),
    ("letterboxd", "Letterboxd"),
    ("linkedin", "LinkedIn"),
    ("x", "X"),
]


class SiteSettings(TimeStampedModel):
    """Singleton (pk=1): the brand, the CTA, the promo and the studio block.

    `version` backs the ETag on both chrome endpoints. It is bumped by a
    post_save receiver connected to the other ten models — never to this one,
    and via a queryset update, which emits no signal and therefore cannot
    recurse.
    """

    # --- brand (navigation.brand, duplicated into footer.brand) ---
    brand_name = models.CharField(max_length=100, default="Cryptid")
    brand_suffix = models.CharField(max_length=100, default="Films")
    brand_href = models.CharField(max_length=255, default="/")
    brand_logo = models.ForeignKey(
        "assets.Asset",
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Required: brand.logo is non-null in the shipped payload.",
    )

    # --- cta (navigation.cta) ---
    cta_label = models.CharField(max_length=100)
    cta_href = models.CharField(max_length=255)

    # --- promo (footer.promo) ---
    promo_eyebrow = models.CharField(max_length=255)
    promo_title = models.CharField(max_length=255)
    promo_link_label = models.CharField(max_length=100)
    promo_link_href = models.CharField(max_length=255)

    # --- studio (footer.studio) ---
    studio_name = models.CharField(max_length=100)
    studio_blurb = models.TextField()
    studio_email = models.EmailField()
    # Footer.jsx:88 calls .replace() on this to build a tel: href. A null here
    # is a TypeError in the browser, so it is NOT NULL and validated non-blank.
    studio_phone = models.CharField(max_length=50)

    # --- Where the studio is ------------------------------------------------
    # Deliberately NOT added to the footer payload. That payload is pinned by
    # a deep-equality contract, so a new key there would break the gate on
    # every page of the site; the Visit page reads these from /api/studio/
    # instead. The ADDRESS still lives above and still feeds the footer, so
    # there remains exactly one place to edit where the studio is.
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        help_text=(
            "Decimal degrees, e.g. 27.713900. Leave BOTH coordinates empty "
            "and the Visit page simply shows no map — better than a pin in "
            "the wrong place."
        ),
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        help_text="Decimal degrees, e.g. 85.294400.",
    )
    map_zoom = models.PositiveSmallIntegerField(
        default=15,
        help_text="1 is the whole world, 19 is a single building. 15 shows the neighbourhood.",
    )
    opening_hours = models.TextField(
        blank=True,
        default="",
        help_text="One line per entry, e.g. \"Sunday to Friday, 10:00 to 18:00\".",
    )
    directions = models.TextField(
        blank=True,
        default="",
        help_text="How to find the studio: nearest landmark, travel time, parking.",
    )

    social_title = models.CharField(max_length=100, default="Follow")

    version = models.PositiveIntegerField(default=1, editable=False)

    class Meta:
        verbose_name = "Site settings"
        verbose_name_plural = "Site settings"

    def __str__(self):
        return f"{self.brand_name} {self.brand_suffix}"

    def clean(self):
        if not self.studio_phone.strip():
            raise ValidationError(
                {
                    "studio_phone": (
                        "Required. The footer builds a tel: link from this value; "
                        "an empty one is a runtime error in the browser."
                    )
                }
            )

    def save(self, *args, **kwargs):
        # Singleton: there is one site.
        self.pk = 1
        super().save(*args, **kwargs)

    @property
    def has_map(self):
        """Both coordinates, or no map at all."""
        return self.latitude is not None and self.longitude is not None

    @classmethod
    def load(cls):
        return cls.objects.select_related("brand_logo").get(pk=1)


class StudioAddressLine(OrderedModel):
    """One line of the studio address, serialized as a plain string.

    Footer.jsx:79 uses the line's own text as the React key, so duplicates
    inside one settings row would produce duplicate keys and a console warning
    plus unstable reconciliation. clean() rejects them.
    """

    settings = models.ForeignKey(
        SiteSettings, on_delete=models.CASCADE, related_name="address_lines"
    )
    text = models.CharField(max_length=255)

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["settings", "text"], name="unique_address_line_per_site"
            )
        ]

    def __str__(self):
        return self.text


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------


class NavItem(OrderedModel):
    """A top-level entry in the bar: Our Movies, Our Services, About Us, Contact."""

    # Serialized as `id`. MobileMenu.jsx:84 puts it in aria-controls, so it has
    # to be unique and valid in a DOM id.
    slug = models.SlugField(max_length=60, unique=True)
    label = models.CharField(max_length=100)
    href_override = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Literal path. Wins over the linked page — use it for routes no Page owns.",
    )
    page = models.ForeignKey(
        "pages.Page", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    description = models.CharField(max_length=255)

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return self.label

    @property
    def href(self):
        """Override first, then the linked page. Renaming a page slug moves
        every link that points at it."""
        return self.href_override or (self.page.path if self.page else "")


class NavGroup(OrderedModel):
    """A column of links inside one mega-menu panel."""

    item = models.ForeignKey(NavItem, on_delete=models.CASCADE, related_name="groups")
    key = models.SlugField(max_length=60)
    title = models.CharField(max_length=100)

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]
        unique_together = [("item", "key")]

    def __str__(self):
        return f"{self.item.label} / {self.title}"


class NavLink(OrderedModel):
    item_description_help = "Shown under the label in the mega panel."

    group = models.ForeignKey(NavGroup, on_delete=models.CASCADE, related_name="links")
    key = models.SlugField(max_length=60)
    label = models.CharField(max_length=100)
    href_override = models.CharField(max_length=255, blank=True, default="")
    page = models.ForeignKey(
        "pages.Page", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    description = models.CharField(max_length=255, help_text=item_description_help)

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]
        unique_together = [("group", "key")]

    def __str__(self):
        return self.label

    @property
    def href(self):
        return self.href_override or (self.page.path if self.page else "")


class NavFeature(TimeStampedModel):
    """The promo card on the right of a mega panel.

    A OneToOne whose ABSENCE is meaningful: MegaPanel.jsx:40 branches its
    three-column vs two-column grid on `featured` being null, so "no row" has
    to serialize as null rather than an empty object.

    Every display field can be AUTHORED or DERIVED. Link a Movie and the card
    tracks the catalogue — change that film's stage and the menu follows.
    Fill a field in anyway and the override wins, which is how the card can
    promote something that is not a film at all (the Stage Two facility card
    on /services does exactly that).
    """

    item = models.OneToOneField(
        NavItem, on_delete=models.CASCADE, related_name="featured"
    )
    movie = models.ForeignKey(
        "films.Movie",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text="Link a film and the card derives from it. Any field filled in below still wins.",
    )

    eyebrow_override = models.CharField(max_length=100, blank=True, default="")
    title_override = models.CharField(max_length=255, blank=True, default="")
    meta_override = models.CharField(max_length=255, blank=True, default="")
    href_override = models.CharField(max_length=255, blank=True, default="")
    image_override = models.ForeignKey(
        "assets.Asset", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    def __str__(self):
        return f"{self.item.label}: {self.title}"

    @property
    def eyebrow(self):
        if self.eyebrow_override:
            return self.eyebrow_override
        if self.movie:
            return self.movie.get_production_stage_display()
        return ""

    @property
    def title(self):
        return self.title_override or (self.movie.title if self.movie else "")

    @property
    def meta(self):
        """"Feature · Winter 2027" — composed by the film, never retyped."""
        return self.meta_override or (self.movie.meta_line if self.movie else "")

    @property
    def href(self):
        return self.href_override or (self.movie.path if self.movie else "")

    @property
    def image(self):
        if self.image_override:
            return self.image_override
        return self.movie.poster if self.movie else None


# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------


class FooterColumn(OrderedModel):
    key = models.SlugField(max_length=60, unique=True)
    title = models.CharField(max_length=100)

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return self.title


class FooterLink(OrderedModel):
    column = models.ForeignKey(
        FooterColumn, on_delete=models.CASCADE, related_name="links"
    )
    key = models.SlugField(max_length=60)
    label = models.CharField(max_length=100)
    href_override = models.CharField(max_length=255, blank=True, default="")
    # Blank means the key is OMITTED from the payload entirely, not emitted as
    # null or "" — Footer.jsx renders the pill on `link.badge &&`.
    badge = models.CharField(
        max_length=40,
        blank=True,
        default="",
        help_text='Small pill beside the label, e.g. "Hiring". Leave empty for none.',
    )
    page = models.ForeignKey(
        "pages.Page", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]
        unique_together = [("column", "key")]

    def __str__(self):
        return self.label

    @property
    def href(self):
        return self.href_override or (self.page.path if self.page else "")


class SocialLink(OrderedModel):
    key = models.SlugField(max_length=60, unique=True)
    label = models.CharField(max_length=100)
    handle = models.CharField(max_length=100)
    # Serialized as `href`: Footer.jsx:131 reads item.href, not item.url.
    url = models.URLField(max_length=255)
    icon = models.CharField(
        max_length=20,
        choices=SOCIAL_ICONS,
        help_text="Must be one of the glyphs SocialIcon.jsx defines, or nothing renders.",
    )

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return self.label


class LegalLink(OrderedModel):
    """Privacy, Terms, Cookies, Accessibility.

    Carries its own label and href in this milestone. M3 adds a nullable FK to
    the legal Page rows; the overrides stay, because the Pages are titled
    "Privacy Policy" while the footer shows the shorter "Privacy".
    """

    key = models.SlugField(max_length=60, unique=True)
    # Kept even once `page` is set: the legal Pages are titled "Privacy Policy"
    # and "Terms of Service" while the footer shows "Privacy" and "Terms".
    # Deriving the label from page.title would fail the M2 equality gate.
    label_override = models.CharField(max_length=100)
    href_override = models.CharField(max_length=255, blank=True, default="")
    page = models.ForeignKey(
        "pages.Page",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        limit_choices_to={"kind": "legal"},
    )

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return self.label_override

    @property
    def label(self):
        return self.label_override

    @property
    def href(self):
        return self.href_override or (self.page.path if self.page else "")
