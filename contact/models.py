"""The four desks and the only write surface on the site.

One app so the entire auth / CSRF / token / throttle / spam story is auditable
in one place.
"""

import hashlib

from django.conf import settings
from django.db import models

from core.models import OrderedModel, TimeStampedModel


class ContactDesk(OrderedModel):
    class Key(models.TextChoices):
        ENQUIRY = "enquiry", "New projects"
        PRESS = "press", "Press desk"
        SUBMISSIONS = "submissions", "Script submissions"
        VISIT = "visit", "Visit the studio"

    key = models.CharField(max_length=20, choices=Key.choices, unique=True)
    title = models.CharField(max_length=120)
    description = models.CharField(max_length=255)
    body = models.TextField(blank=True, default="", help_text="Markdown. Optional.")
    routing_email = models.EmailField()
    # submissions and visit are informational. "Via accredited agents" is not
    # an open window, and api.js sets Content-Type: application/json on every
    # body, so a file upload is not expressible through the shipped transport
    # at all.
    is_form = models.BooleanField(
        default=False, help_text="Does this desk accept submissions through the site?"
    )

    class Meta(OrderedModel.Meta):
        abstract = False
        ordering = ["position", "pk"]

    def __str__(self):
        return self.title


def hash_ip(raw_ip):
    """Salted hash, never a raw address.

    A contact form does not need to know who someone is, only whether two
    submissions came from the same place. Hashing with SECRET_KEY keeps that
    signal without storing a personal identifier.
    """
    if not raw_ip:
        return ""
    salted = f"{settings.SECRET_KEY}:{raw_ip}".encode()
    return hashlib.sha256(salted).hexdigest()


class Submission(TimeStampedModel):
    """One table, a desk discriminator, two per-desk serializers.

    The forms share most of their fields and the studio wants one inbox with a
    filter — two tables would mean two changelists and a union query to show
    them together.
    """

    class Desk(models.TextChoices):
        ENQUIRY = "enquiry", "New project"
        PRESS = "press", "Press"

    class Status(models.TextChoices):
        NEW = "new", "New"
        READ = "read", "Read"
        REPLIED = "replied", "Replied"
        SPAM = "spam", "Spam"

    class RequestType(models.TextChoices):
        INTERVIEW = "interview", "Interview"
        SCREENER = "screener", "Screener"

    desk = models.CharField(max_length=20, choices=Desk.choices, db_index=True)

    # --- shared ---
    name = models.CharField(max_length=160)
    email = models.EmailField()
    organisation = models.CharField(max_length=160, blank=True, default="")
    phone = models.CharField(max_length=60, blank=True, default="")
    message = models.TextField()
    consent = models.BooleanField(default=False)

    # --- enquiry only ---
    project_type = models.CharField(max_length=80, blank=True, default="")
    budget_range = models.CharField(max_length=80, blank=True, default="")
    timeline = models.CharField(max_length=80, blank=True, default="")

    # --- press only ---
    outlet = models.CharField(max_length=160, blank=True, default="")
    request_type = models.CharField(
        max_length=20, choices=RequestType.choices, blank=True, default=""
    )
    # Resolved against the catalogue rather than stored as free text, so
    # "title of interest" cannot drift from a film that exists.
    movie = models.ForeignKey(
        "films.Movie", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    deadline = models.DateField(null=True, blank=True)

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.NEW, db_index=True
    )
    # Salted, never the raw address.
    remote_ip_hash = models.CharField(max_length=64, blank=True, default="")
    user_agent = models.CharField(max_length=320, blank=True, default="")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_desk_display()} from {self.name}"
