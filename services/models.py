"""Eight of the 38 routes.

Modelled now rather than deferred because the content already exists verbatim:
the navigation module carries all eight labels, all eight one-line summaries
and the two presentation buckets. Promoting it costs nothing to invent.

THE SLUG COMES FROM THE HREF, NEVER FROM THE NAV LINK'S `id`. The first link
is `{ id: 'full-service', href: '/services/production' }` — transcribing the
id would produce `/services/full-service`, which is not one of the 38 routes,
and the link backfill would then silently match nothing for that row. The ids
are per-placement React keys: the footer uses `post` for the same target the
menu calls `editorial`.
"""

from django.db import models

from core.models import OrderedModel, PublishableModel, TimeStampedModel


class ServiceBucket(OrderedModel):
    """Production / Post-production.

    A model rather than a choices field: the mega-menu renders buckets as
    group headings, and retitling one should be an edit, not a migration.
    """

    key = models.SlugField(max_length=40, unique=True)
    title = models.CharField(max_length=100)

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return self.title


class ServiceOffering(TimeStampedModel, PublishableModel, OrderedModel):
    slug = models.SlugField(max_length=60, unique=True)
    label = models.CharField(max_length=120)
    summary = models.CharField(
        max_length=255,
        help_text="The one-liner shown under the label in the menu.",
    )
    # Ships EMPTY on all eight. No long-form service copy exists anywhere in
    # the repo, and writing it is not a backend task — the field is here so an
    # editor can fill it in without a migration.
    body = models.TextField(blank=True, default="", help_text="Markdown. Optional.")
    bucket = models.ForeignKey(
        ServiceBucket, on_delete=models.PROTECT, related_name="offerings"
    )
    hero = models.ForeignKey(
        "assets.Asset", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self):
        return self.label

    @property
    def path(self):
        return f"/services/{self.slug}"
