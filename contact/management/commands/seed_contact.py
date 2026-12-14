"""Seed the contact desks, idempotently on `key`.

`visit` is is_form=False: it is informational, and api.js sets
Content-Type: application/json on every request body, so a file upload is not
expressible through the shipped transport at all.

The script-submissions desk was removed at the client's request. Its Key
member is kept so existing Submission rows keep a readable label; the seed
simply no longer creates the desk, and `prune` deletes it.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from contact.models import ContactDesk

K = ContactDesk.Key

DESKS = [
    (K.ENQUIRY, "New Projects", "Briefs, budgets and bookings", "hello@cryptidfilms.com", True),
    (K.PRESS, "Press Desk", "Interviews and screeners", "press@cryptidfilms.com", True),
    (K.VISIT, "Visit the Studio", "Kathmandu, Nepal", "hello@cryptidfilms.com", False),
]

BODIES = {
    # No body: the address lives on SiteSettings and is rendered by the Visit
    # page itself. Repeating it here is how the site came to publish two
    # different addresses at once.
}


class Command(BaseCommand):
    help = "Seed the contact desks."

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

        # A desk dropped from DESKS must actually disappear. Without this the
        # row survives every re-seed and the card comes back on the site.
        removed, _ = ContactDesk.objects.exclude(
            key__in=[key for key, *_rest in DESKS]
        ).delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {ContactDesk.objects.count()} desks "
                f"({removed} removed) "
                f"({ContactDesk.objects.filter(is_form=True).count()} accept submissions)."
            )
        )
