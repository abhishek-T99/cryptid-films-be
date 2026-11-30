"""Seed the two buckets and eight offerings from the frozen contract.

Read from `core/fixtures/chrome_contract.json` rather than retyped, so the
labels and summaries cannot drift from what the menu already shows.

THE SLUG COMES FROM THE HREF. The first link is
`{ id: 'full-service', href: '/services/production' }` — using the id would
create `/services/full-service`, which is not one of the 38 routes.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from services.models import ServiceBucket, ServiceOffering

CONTRACT = Path(__file__).resolve().parents[3] / "core" / "fixtures" / "chrome_contract.json"


class Command(BaseCommand):
    help = "Seed service buckets and offerings from the frozen contract."

    @transaction.atomic
    def handle(self, *args, **options):
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        services_menu = next(
            item for item in contract["navigation"]["menu"] if item["id"] == "services"
        )

        offering_position = 0
        for bucket_position, group in enumerate(services_menu["groups"]):
            bucket, _ = ServiceBucket.objects.update_or_create(
                key=group["id"],
                defaults={"title": group["title"], "position": bucket_position},
            )

            for link in group["links"]:
                # From the href, NOT from link["id"].
                slug = link["href"].rstrip("/").rsplit("/", 1)[-1]
                ServiceOffering.objects.update_or_create(
                    slug=slug,
                    defaults={
                        "label": link["label"],
                        "summary": link["description"],
                        "bucket": bucket,
                        "position": offering_position,
                    },
                )
                offering_position += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {ServiceBucket.objects.count()} buckets and "
                f"{ServiceOffering.objects.count()} offerings: "
                + ", ".join(ServiceOffering.objects.values_list("slug", flat=True))
            )
        )
