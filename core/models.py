"""Abstract bases shared by every app.

Nothing here creates a table — these are `abstract = True` mixins that domain
models inherit, so field names and ordering semantics stay identical across
apps instead of being retyped.
"""

from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class OrderedModel(models.Model):
    """Author-controlled ordering.

    `position` is deliberately NEVER serialized: no field in either frozen
    payload carries a position, so the order the editor sets has to live in a
    column the client never sees. The client receives rows already in order.
    """

    position = models.PositiveSmallIntegerField(default=0, db_index=True)

    class Meta:
        abstract = True
        ordering = ["position", "pk"]


class AwardOutcome(models.TextChoices):
    """How an award went. Shared by films.Accolade and people.Achievement.

    A Best Director win is the same kind of fact whether it is listed under
    the film or under the director, and both pages render it the same way.
    Defining it once here is also what keeps `people` from importing `films`:
    the dependency already runs the other way, because films.Credit carries
    the person FK.
    """

    WON = "won", "Won"
    NOMINATED = "nominated", "Nominated"
    SELECTED = "selected", "Official selection"


# Wins above nominations above selections, then the editor's order within
# each tier. A page that buries its one win under six selections is doing
# itself a disservice, and sorting on `position` alone would allow it.
OUTCOME_RANK = {
    AwardOutcome.WON: 0,
    AwardOutcome.NOMINATED: 1,
    AwardOutcome.SELECTED: 2,
}


class PublishedQuerySet(models.QuerySet):
    def live(self):
        """Rows the public API may return. Every public view calls this."""
        return self.filter(is_published=True)


class PublishableModel(models.Model):
    """Draft/live state for editorial content.

    Inherited by Page, Movie and ServiceOffering — deliberately NOT by the
    chrome models. A draft state on navigation would double every serializer
    path to protect a one-person editorial team from a mistake they can undo
    by editing the row back.
    """

    is_published = models.BooleanField(default=True, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)

    objects = PublishedQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        # Stamp the first time it goes live, and never overwrite it after.
        if self.is_published and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)
