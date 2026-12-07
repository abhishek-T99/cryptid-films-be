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


# Dummy long-form copy, one per offering. Plain paragraphs, NO MARKDOWN
# SYNTAX: the frontend still renders `body` as plain text, so a "## heading"
# here would show its hashes to a visitor.
#
# BACKEND_PLAN shipped `body` empty on all eight rows and said writing the
# copy was not a backend task. Still true — this is scaffolding so the page
# can be judged against something shaped like real copy, not finished
# marketing.
BODIES = {
    'production': 'We take films from development through to delivery: scheduling, budgeting, crewing, the shoot itself, and every stage of post.\n\nMost of our full-service work is for directors and producers from outside Nepal who need a company on the ground that can carry a production rather than service one. We do not take a project on unless we can crew it from people we have worked with before.',
    'line-production': 'Budgets, schedules, crew and permits, for productions that arrive with their own director and department heads.\n\nWe have line-produced across the Kathmandu valley, the Annapurna circuit and the Terai. The limiting factor on a Nepal shoot is almost never the crew and almost always the road, and we budget accordingly.',
    'cinematography': 'Camera and lighting teams, with or without kit.\n\nOur regular crews shoot on ARRI and Sony bodies and own a working set of spherical primes. We are comfortable working small and handheld, and equally comfortable being told to slow down and put it on a head.',
    'locations': 'Scouting, permits and site management anywhere in the country.\n\nWe hold standing relationships with the municipalities we film in most often, which turns a three-week permit into a three-day one. Scouting packages include access notes, power, travel times at the hour you intend to shoot, and an honest read on weather risk.',
    'editorial': 'Offline and online, in two suites upstairs from the stage.\n\nOur editors cut on Avid and Resolve. Remote cutting is set up as standard, with dailies turned round overnight for productions in other time zones.',
    'colour': 'Grading and mastering in a theatre calibrated for HDR.\n\nWe deliver Rec.709, HDR10 and Dolby Vision masters, and we will argue with you about which one the film actually wants. Remote sessions are supported with a calibrated reference stream.',
    'sound': 'Design, mix and original music, from location recording through to the final print master.\n\nThe mix room is 5.1, with Atmos delivered through a partner facility. Our sound designers record their own atmospheres, which is why the library is full of places rather than effects.',
    'vfx': 'Compositing, clean-up, matte work and motion graphics.\n\nMost of what we do is invisible: removing a power line, extending a ridge, taking a crew reflection out of a window. We take on set extension and creature work case by case, and we will say plainly when a shot wants a bigger house than ours.',
}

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
                        "body": BODIES.get(slug, ""),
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
