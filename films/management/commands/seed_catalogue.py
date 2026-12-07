"""A demo catalogue covering every facet the frontend filters on.

Idempotent on `slug`.

Deliberately includes a film that is BOTH `in_production` and `is_now_showing`
— the state a single status enum cannot represent, and the reason the two are
separate fields. A test asserts that film appears under both routes.

Every row gets the shipped placeholder poster, so the nine movie routes can be
built against real data before anyone uploads artwork.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from assets.models import Asset
from films.models import Accolade, Credit, HomeRail, Movie, MovieStill, MovieVideo

F, S = Movie.Format, Movie.Stage

# Three distinct wide placeholders, so a carousel of them still reads as
# three different films rather than one image repeated.
BACKDROPS = [
    "/backdrop-ridge.svg",
    "/backdrop-coast.svg",
    "/backdrop-interior.svg",
]

# Card art, rotated the same way so a rail of three does not show one image
# three times. Index 0 MUST stay "/placeholder-poster.svg": the chrome
# contract pins the mega-menu featured card's src to exactly that string, and
# the card derives its image from the film at position 0.
POSTERS = [
    "/placeholder-poster.svg",
    "/poster-coast.svg",
    "/poster-interior.svg",
    "/poster-forest.svg",
    "/poster-road.svg",
]

# The homepage rows. Editable afterwards — these are just sensible defaults.
RAILS = [
    ("now-showing", "Now showing", "In cinemas and streaming", HomeRail.Source.NOW_SHOWING, "/movies/now-showing"),
    ("in-production", "In production", "Currently shooting", HomeRail.Source.IN_PRODUCTION, "/movies/in-production"),
    ("features", "Feature films", "Full-length narrative work", HomeRail.Source.FEATURES, "/movies/features"),
    ("documentaries", "Documentaries", "Non-fiction and long-form reporting", HomeRail.Source.DOCUMENTARIES, "/movies/documentaries"),
    ("shorts", "Short films", "Under forty minutes", HomeRail.Source.SHORTS, "/movies/shorts"),
    ("series", "Episodic & series", "Multi-part storytelling", HomeRail.Source.SERIES, "/movies/series"),
]

# A synopsis for every film, so the detail page is never a logline and a gap.
SYNOPSES = {
    "the-hollow-season": (
        "Two winters after the survey went quiet, Pema walks back into the "
        "valley that took her father, carrying his instruments and his "
        "unfinished map.\n\n"
        "What she finds is not an answer but a record: forty rolls of film, a "
        "logbook in a hand she does not recognise, and a village that has "
        "agreed, without discussing it, never to mention any of it."
    ),
    "signal-from-the-ridge": (
        "A radio engineer posted to a relay station above the treeline spends "
        "his evenings listening to nothing in particular.\n\n"
        "In the third month, something on the band answers him back, in his "
        "own voice, a half-second late."
    ),
    "the-long-walk-home": (
        "When the border closes without warning, three siblings decide to "
        "carry their mother the ninety kilometres back to the village she "
        "was born in.\n\n"
        "They have four days, one handcart, and a disagreement about what she "
        "would have wanted that none of them is willing to finish."
    ),
    "paper-lanterns": (
        "On the last night of the festival, a woman who has come home to sell "
        "the family house lets one lantern go for every year she was away."
    ),
    "nine-bends": (
        "A truck driver takes the mountain road he has driven for twenty "
        "years, and finds it has one more bend than he remembers."
    ),
    "the-salt-road": (
        "The last caravan to cross the salt flats on foot, filmed across the "
        "eleven weeks it took, with the traders who say it will not run "
        "again.\n\n"
        "A record of a route, and of the arithmetic that finally closed it."
    ),
    "after-the-quake": (
        "Ten years on, four families rebuild in the same place for four "
        "different reasons."
    ),
    "cryptid-country": (
        "A folklorist and a sceptic drive the length of the country asking "
        "the same question in sixty villages, and get sixty answers that "
        "disagree about everything except the shape."
    ),
    "the-understudy": (
        "A company of actors keeps rehearsing a play whose lead has not "
        "arrived, and gradually stops expecting her."
    ),
}

# Which films take a turn in the hero, in order.
HERO_SLUGS = ["the-hollow-season", "signal-from-the-ridge", "the-long-walk-home"]

# slug, title, format, stage, now_showing, year, window, logline
CATALOGUE = [
    (
        "the-hollow-season",
        "The Hollow Season",
        F.FEATURE, S.IN_PRODUCTION, False, 2027, "Winter 2027",
        "A surveyor returns to the valley that swallowed her father.",
    ),
    (
        "signal-from-the-ridge",
        "Signal From the Ridge",
        # BOTH in production AND now showing — the case the two axes exist for.
        F.FEATURE, S.IN_PRODUCTION, True, 2026, "In cinemas",
        "A radio engineer hears something answer back.",
    ),
    (
        "the-long-walk-home",
        "The Long Walk Home",
        F.FEATURE, S.COMPLETED, True, 2025, "Streaming now",
        "Three siblings carry their mother's body across a closed border.",
    ),
    (
        "paper-lanterns",
        "Paper Lanterns",
        F.SHORT, S.COMPLETED, False, 2024, "",
        "Twelve minutes in a flooded printing house.",
    ),
    (
        "nine-bends",
        "Nine Bends",
        F.SHORT, S.DEVELOPMENT, False, None, "2027",
        "A courier takes the mountain road one last time.",
    ),
    (
        "the-salt-road",
        "The Salt Road",
        F.DOCUMENTARY, S.COMPLETED, False, 2023, "",
        "The last families working the high-altitude salt pans.",
    ),
    (
        "after-the-quake",
        "After the Quake",
        F.DOCUMENTARY, S.IN_PRODUCTION, False, 2026, "Autumn 2026",
        "Ten years on from the rebuild that never finished.",
    ),
    (
        "cryptid-country",
        "Cryptid Country",
        F.SERIES, S.DEVELOPMENT, False, None, "2028",
        "Six episodes on the creatures a landscape invents for itself.",
    ),
    (
        "the-understudy",
        "The Understudy",
        F.SERIES, S.COMPLETED, True, 2024, "Streaming now",
        "A touring company where everyone is somebody else's second choice.",
    ),
]


# --- The dressed films ----------------------------------------------------
# Three films carry detail, at three different depths, so every state of the
# page is reachable: one with everything, one with partial specs and no
# trailer, one with awards and a trailer but no crew. The remaining six stay
# bare on purpose — a page that only looks right when every field is filled
# is not finished, and the empty ones are the test.

TECHNICAL = {
    "the-hollow-season": {
        "runtime_minutes": 108,
        "aspect_ratio": "2.39:1",
        "shooting_format": "ARRI Alexa 35, 4.6K",
        "sound_format": "Dolby Atmos",
        "colour": "HDR10",
        "language": "Nepali, English",
    },
    # Partial on purpose: the blank-field rule is only visible when some are.
    "signal-from-the-ridge": {
        "runtime_minutes": 96,
        "aspect_ratio": "1.85:1",
        "language": "Nepali",
    },
    "the-long-walk-home": {
        "runtime_minutes": 124,
        "language": "Nepali, Maithili",
        "sound_format": "5.1",
    },
}

CREDITS = {
    "the-hollow-season": [
        ("directing", "Director", "Asha Rai"),
        ("writing", "Screenplay", "Asha Rai"),
        ("writing", "Story", "Bikram Thapa"),
        ("producing", "Producer", "Maya Gurung"),
        ("producing", "Executive Producer", "Cryptid Films"),
        ("cast", "Pema", "Tsering Dolma"),
        ("cast", "The Surveyor", "Nima Sherpa"),
        ("cast", "Dorje", "Karma Wangchuk"),
        ("camera", "Director of Photography", "Ravi Shrestha"),
        ("camera", "Gaffer", "Sunil Maharjan"),
        ("editorial", "Editor", "Prakash Joshi"),
        ("sound", "Sound Designer", "Anju Lama"),
        ("music", "Original Score", "Deepak Bajracharya"),
    ],
    "signal-from-the-ridge": [
        ("directing", "Director", "Dipesh Karki"),
        ("writing", "Screenplay", "Sapana Rana"),
        ("producing", "Producer", "Maya Gurung"),
        ("cast", "The Engineer", "Nima Sherpa"),
        ("camera", "Director of Photography", "Ravi Shrestha"),
        ("camera", "Camera Operator", "Tara Magar"),
        ("editorial", "Editor", "Prakash Joshi"),
        ("editorial", "Colourist", "Nabin Adhikari"),
        ("sound", "Sound Designer", "Anju Lama"),
        ("sound", "Re-recording Mixer", "Kiran Tamang"),
    ],
    # None at all, so a film with awards and no crew is reachable.
    "the-long-walk-home": [],
}

ACCOLADES = {
    "the-hollow-season": [
        ("won", "Kathmandu International Mountain Film Festival", "Best Feature", "", 2027),
        ("nominated", "Busan International Film Festival", "New Currents Award", "", 2027),
        ("selected", "Rotterdam International Film Festival", "", "Bright Future", 2027),
    ],
    "the-long-walk-home": [
        ("won", "Nepal National Film Awards", "Best Feature", "", 2025),
        ("won", "Nepal National Film Awards", "Best Editing", "", 2025),
        ("selected", "Busan International Film Festival", "", "A Window on Asian Cinema", 2025),
    ],
    "signal-from-the-ridge": [],
}

CLIPS = {
    "the-hollow-season": [
        ("/backdrop-ridge.svg", "The survey camp, first light"),
        ("/backdrop-coast.svg", "Crossing the inlet"),
        ("/backdrop-interior.svg", "The empty house"),
    ],
    "signal-from-the-ridge": [
        ("/backdrop-coast.svg", "The relay station"),
        ("/backdrop-ridge.svg", "Above the treeline"),
    ],
    "the-long-walk-home": [],
}

VIDEOS = {
    "the-hollow-season": [
        ("trailer", "Official Trailer", "https://www.youtube.com/watch?v=aqz-KE-bpKQ"),
        ("teaser", "Teaser", "https://vimeo.com/76979871"),
    ],
    "the-long-walk-home": [
        ("trailer", "Official Trailer", "https://www.youtube.com/watch?v=LXb3EKWsInQ"),
    ],
    "signal-from-the-ridge": [],
}

DRESSED_SLUGS = ["the-hollow-season", "signal-from-the-ridge", "the-long-walk-home"]

class Command(BaseCommand):
    help = "Seed a demo film catalogue covering all formats and stages."

    @transaction.atomic
    def handle(self, *args, **options):
        posters = [
            Asset.objects.update_or_create(
                src_fallback=src,
                defaults={
                    "alt": "",
                    "title": f"Placeholder poster {index + 1}",
                    "width": 400,
                    "height": 600,
                },
            )[0]
            for index, src in enumerate(POSTERS)
        ]
        backdrops = [
            Asset.objects.update_or_create(
                src_fallback=src,
                defaults={
                    "alt": "",
                    "title": f"Placeholder backdrop {index + 1}",
                    "width": 2100,
                    "height": 900,
                },
            )[0]
            for index, src in enumerate(BACKDROPS)
        ]

        for position, row in enumerate(CATALOGUE):
            slug, title, fmt, stage, now_showing, year, window, logline = row
            Movie.objects.update_or_create(
                slug=slug,
                defaults={
                    "title": title,
                    "format": fmt,
                    "production_stage": stage,
                    "is_now_showing": now_showing,
                    "release_year": year,
                    "release_window": window,
                    "logline": logline,
                    "synopsis": SYNOPSES.get(slug, ""),
                    "poster": posters[position % len(posters)],
                    # Rotated so neighbouring cards do not share a still.
                    "backdrop": backdrops[position % len(backdrops)],
                    "position": position,
                    "is_hero": slug in HERO_SLUGS,
                    "hero_position": (
                        HERO_SLUGS.index(slug) if slug in HERO_SLUGS else 0
                    ),
                },
            )

        for rail_position, (key, title, subtitle, source, href) in enumerate(RAILS):
            HomeRail.objects.update_or_create(
                key=key,
                defaults={
                    "title": title,
                    "subtitle": subtitle,
                    "source": source,
                    "href": href,
                    "position": rail_position,
                },
            )

        self._seed_detail()


        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Movie.objects.count()} films "
                f"({Movie.objects.filter(is_now_showing=True).count()} now showing, "
                f"{Movie.objects.filter(production_stage=S.IN_PRODUCTION).count()} in production), "
                f"{Movie.objects.filter(is_hero=True).count()} in the hero reel, "
                f"{HomeRail.objects.count()} homepage rails."
            )
        )

    def _seed_detail(self):
        """Dress the films that carry detail, at three different depths.

        Idempotent like the rest of this command: child rows are cleared and
        rewritten rather than appended, so a second run does not leave a film
        credited twice.
        """
        for slug in DRESSED_SLUGS:
            film = Movie.objects.filter(slug=slug).first()
            if film is None:
                continue

            specs = TECHNICAL.get(slug, {})
            if specs:
                for field, value in specs.items():
                    setattr(film, field, value)
                film.save(update_fields=list(specs))

            film.credits.all().delete()
            Credit.objects.bulk_create(
                [
                    Credit(
                        movie=film,
                        department=department,
                        role=role,
                        name=name,
                        position=index,
                    )
                    for index, (department, role, name) in enumerate(
                        CREDITS.get(slug, [])
                    )
                ]
            )

            film.accolades.all().delete()
            Accolade.objects.bulk_create(
                [
                    Accolade(
                        movie=film,
                        outcome=outcome,
                        body=body,
                        award=award,
                        category=category,
                        year=year,
                        position=index,
                    )
                    for index, (outcome, body, award, category, year) in enumerate(
                        ACCOLADES.get(slug, [])
                    )
                ]
            )

            film.stills.all().delete()
            for index, (src, caption) in enumerate(CLIPS.get(slug, [])):
                asset, _ = Asset.objects.update_or_create(
                    src_fallback=src,
                    defaults={"alt": caption, "title": caption},
                )
                MovieStill.objects.create(
                    movie=film, asset=asset, caption=caption, position=index
                )

            film.videos.all().delete()
            for index, (kind, title, url) in enumerate(VIDEOS.get(slug, [])):
                # Not bulk_create: MovieVideo.save() validates the URL, and
                # bulk_create skips save() entirely.
                MovieVideo.objects.create(
                    movie=film, kind=kind, title=title, url=url, position=index
                )
