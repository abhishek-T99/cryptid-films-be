"""Seed the roster, and link it to the credit rolls that already name it.

Idempotent on `slug`, like every other seed in this project.

THE BACKFILL IS THE POINT. films.Credit shipped with free-text names, and
this is the upgrade BACKEND_PLAN said would be cheap and additive: match a
credit's typed name against a roster person and attach the FK. It runs on
every seed, so a person added later picks up the credits that already named
them without anyone editing those rows by hand.

Three people in every department, and bios on roughly half of them. The
profile rule is derived from the bio, so a roster where everyone had one
would never exercise the unlinked tile — which is the case most likely to
be wrong, and the one you cannot see unless the data contains it.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from assets.models import Asset
from films.models import Credit
from people.models import Achievement, Person

PORTRAITS = [
    "/portrait-ash.svg",
    "/portrait-clay.svg",
    "/portrait-moss.svg",
    "/portrait-plum.svg",
    "/portrait-dune.svg",
    "/portrait-slate.svg",
]

# (slug, name, role, department, bio)
#
# Ordered the way the page reads. Every name that already appears in a
# seeded credit roll is here, so the backfill has something to match and the
# film pages gain working links to profiles.
PEOPLE = [
    # --- Directing --------------------------------------------------------
    (
        "asha-rai", "Asha Rai", "Director", "directing",
        "Asha founded Cryptid Films in 2014 after a decade shooting "
        "documentary in the mid-hills. Her work returns, again and again, to "
        "people who go back to places that have already cost them something.\n\n"
        "She still operates her own second camera on location, which the crew "
        "has given up arguing about.",
    ),
    (
        "dipesh-karki", "Dipesh Karki", "Second Unit Director", "directing",
        "Dipesh joined for a fortnight of pickups on the studio's second "
        "feature and has not left since. He runs second unit, which on a "
        "Cryptid shoot usually means the weather work nobody else wants.",
    ),
    ("sabina-lamichhane", "Sabina Lamichhane", "First Assistant Director", "directing", ""),

    # --- Writing ----------------------------------------------------------
    (
        "bikram-thapa", "Bikram Thapa", "Writer", "writing",
        "Bikram writes the first draft longhand and refuses to explain why. "
        "He has story credit on every Cryptid feature to date.",
    ),
    (
        "sapana-rana", "Sapana Rana", "Script Editor", "writing",
        "Sapana has edited every Cryptid script since 2019. She describes the "
        "job as asking the same question until the answer stops changing.",
    ),
    ("hari-poudel", "Hari Poudel", "Story Consultant", "writing", ""),

    # --- Producing --------------------------------------------------------
    (
        "maya-gurung", "Maya Gurung", "Producer", "producing",
        "Maya has produced every Cryptid feature since the studio's second "
        "year. She came to film from logistics, which is why the trucks "
        "arrive when the light does.\n\n"
        "She runs the studio's co-production relationships across South Asia.",
    ),
    ("rabin-khatri", "Rabin Khatri", "Line Producer", "producing", ""),
    (
        "nisha-pradhan", "Nisha Pradhan", "Production Manager", "producing",
        "Nisha has scheduled every Cryptid shoot since 2021, including the "
        "one that moved three times in a week.",
    ),

    # --- Camera -----------------------------------------------------------
    (
        "ravi-shrestha", "Ravi Shrestha", "Director of Photography", "camera",
        "Ravi shoots almost entirely on location and almost entirely in "
        "available light, a preference he describes as laziness and everyone "
        "else describes as a signature.",
    ),
    ("sunil-maharjan", "Sunil Maharjan", "Gaffer", "camera", ""),
    ("tara-magar", "Tara Magar", "Camera Operator", "camera", ""),

    # --- Editorial --------------------------------------------------------
    (
        "prakash-joshi", "Prakash Joshi", "Editor", "editorial",
        "Prakash cut his first feature in a rented room above a print shop in "
        "Patan and has cut every Cryptid feature since.",
    ),
    (
        "nabin-adhikari", "Nabin Adhikari", "Colourist", "editorial",
        "Nabin grades in a room with no windows and one lamp, which he says "
        "is the only honest way to judge a night exterior.",
    ),
    ("riya-basnet", "Riya Basnet", "Assistant Editor", "editorial", ""),

    # --- Sound ------------------------------------------------------------
    (
        "anju-lama", "Anju Lama", "Sound Designer", "sound",
        "Anju records most of her own atmospheres, often months before a "
        "shoot. The studio's sound library is largely her holidays.",
    ),
    ("kiran-tamang", "Kiran Tamang", "Re-recording Mixer", "sound", ""),
    ("suman-shakya", "Suman Shakya", "Boom Operator", "sound", ""),

    # --- Music ------------------------------------------------------------
    (
        "deepak-bajracharya", "Deepak Bajracharya", "Composer", "music",
        "Deepak scores to picture but writes away from it, usually on a "
        "harmonium older than the studio.",
    ),
    ("laxmi-shrestha", "Laxmi Shrestha", "Music Supervisor", "music", ""),
    ("arjun-bista", "Arjun Bista", "Orchestrator", "music", ""),

    # --- Cast -------------------------------------------------------------
    (
        "tsering-dolma", "Tsering Dolma", "Actor", "cast",
        "Tsering played Pema in The Hollow Season, her first screen role "
        "after eleven years on stage in Kathmandu.",
    ),
    (
        "nima-sherpa", "Nima Sherpa", "Actor", "cast",
        "Nima has appeared in three Cryptid features, twice as a man walking "
        "away from something and once as the thing itself.",
    ),
    ("karma-wangchuk", "Karma Wangchuk", "Actor", "cast", ""),
]

# (person slug, outcome, body, award, year)
ACHIEVEMENTS = [
    ("asha-rai", "won", "Nepal National Film Awards", "Best Director", 2026),
    ("asha-rai", "nominated", "Busan International Film Festival", "New Currents Award", 2027),
    ("asha-rai", "selected", "Berlinale Talents", "", 2019),
    ("maya-gurung", "selected", "Rotterdam Producers Lab", "", 2025),
    ("maya-gurung", "won", "Film Bazaar Co-Production Market", "Best Project", 2023),
    ("ravi-shrestha", "won", "Nepal National Film Awards", "Best Cinematography", 2024),
    ("prakash-joshi", "nominated", "Nepal National Film Awards", "Best Editing", 2025),
    ("nabin-adhikari", "selected", "Asian Colour Forum", "", 2025),
    ("anju-lama", "won", "Asian Sound Awards", "Best Sound Design", 2026),
    ("deepak-bajracharya", "nominated", "Nepal National Film Awards", "Best Original Score", 2024),
    ("tsering-dolma", "won", "Kathmandu International Mountain Film Festival", "Best Performance", 2027),
    ("bikram-thapa", "nominated", "Nepal National Film Awards", "Best Screenplay", 2026),
]


class Command(BaseCommand):
    help = "Seed the studio roster and backfill credit links."

    @transaction.atomic
    def handle(self, *args, **options):
        people = {}
        for position, (slug, name, role, department, bio) in enumerate(PEOPLE):
            # Rotated so no two neighbours in the grid share a backdrop.
            photo, _ = Asset.objects.update_or_create(
                src_fallback=PORTRAITS[position % len(PORTRAITS)],
                defaults={"alt": "", "title": "Portrait placeholder"},
            )
            person, _ = Person.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "role": role,
                    "department": department,
                    "photo": photo,
                    "bio": bio,
                    "position": position,
                    "is_published": True,
                },
            )
            people[slug] = person

        for person in people.values():
            person.achievements.all().delete()
        for position, (slug, outcome, body, award, year) in enumerate(ACHIEVEMENTS):
            Achievement.objects.create(
                person=people[slug],
                outcome=outcome,
                body=body,
                award=award,
                year=year,
                position=position,
            )

        linked = self.backfill_credits()

        profiles = sum(1 for p in people.values() if p.has_profile)
        departments = len({p.department for p in people.values()})
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(people)} people across {departments} departments "
                f"({profiles} with a profile page), {len(ACHIEVEMENTS)} "
                f"achievements, {linked} credits linked."
            )
        )

    def backfill_credits(self):
        """Attach the FK wherever a credit's typed name matches the roster.

        Only fills credits that have no person yet, so a deliberate link is
        never overwritten. The typed name is left in place: it is what shows
        if the person is ever unlinked, and clearing it would lose data to
        save a column.
        """
        by_name = {p.name.casefold(): p for p in Person.objects.all()}
        linked = 0
        for credit in Credit.objects.filter(person__isnull=True).iterator():
            person = by_name.get(credit.name.casefold())
            if person:
                credit.person = person
                credit.save(update_fields=["person"])
                linked += 1
        return linked
