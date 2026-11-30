"""Seed the four contact desks, idempotently on `key`.

`submissions` and `visit` are is_form=False: "Via accredited agents" is not an
open window, and api.js sets Content-Type: application/json on every request
body, so a file upload is not expressible through the shipped transport at all.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from contact.models import ContactDesk

K = ContactDesk.Key

DESKS = [
    (K.ENQUIRY, "New Projects", "Briefs, budgets and bookings", "hello@cryptidfilms.com", True),
    (K.PRESS, "Press Desk", "Interviews and screeners", "press@cryptidfilms.com", True),
    (K.SUBMISSIONS, "Script Submissions", "Via accredited agents", "submissions@cryptidfilms.com", False),
    (K.VISIT, "Visit the Studio", "Kathmandu, Nepal", "hello@cryptidfilms.com", False),
]

BODIES = {
    K.SUBMISSIONS: (
        "We read scripts submitted through accredited agents only. "
        "Unsolicited material sent directly cannot be returned or considered."
    ),
    K.VISIT: (
        "The studio is in Jhamsikhel, Lalitpur. Visits are by appointment — "
        "write to us first and we will arrange a time."
    ),
}


class Command(BaseCommand):
    help = "Seed the four contact desks."

    @transaction.atomic
    def handle(self, *args, **options):
        for position, (key, title, description, email, is_form) in enumerate(DESKS):
            ContactDesk.objects.update_or_create(
                key=key,
                defaults={
                    "title": title,
                    "description": description,
                    "routing_email": email,
                    "is_form": is_form,
                    "body": BODIES.get(key, ""),
                    "position": position,
                },
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {ContactDesk.objects.count()} desks "
                f"({ContactDesk.objects.filter(is_form=True).count()} accept submissions)."
            )
        )
