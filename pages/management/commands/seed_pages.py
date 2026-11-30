"""Seed the 19 pages-owned routes.

Idempotent on `path`, because M3 and later milestones re-run it.

Route ownership across the whole site (38 routes):
    19  pages      — this command
     9  films      — M4, GET /api/movies/
     8  services   — M5, GET /api/services/
     2  contact    — M6, GET /api/contact/desks/

The section-root intros are the real strings from the frontend's navigation
module, so the four roots stop being retyped copies of the menu descriptions.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from pages.models import Page

K = Page.Kind

# (path, kind, title, intro)
PAGES = [
    ("/", K.HOME, "Cryptid Films", "Features, shorts and documentaries."),
    # --- section roots: intros taken from navigation.js ---
    ("/movies", K.SECTION, "Our Movies", "Everything we have made, and what is on the way."),
    ("/services", K.SECTION, "Our Services", "What we take on for other studios and brands."),
    ("/about", K.SECTION, "About Us", "The people behind the work."),
    ("/contact", K.SECTION, "Contact", "Get in touch with the right desk."),
    # --- about singletons ---
    ("/about/story", K.DOCUMENT, "Our Story", "How Cryptid started."),
    ("/about/approach", K.DOCUMENT, "How We Work", "Our process, start to finish."),
    ("/about/sustainability", K.DOCUMENT, "Sustainability", "Our production standards."),
    ("/about/facilities", K.DOCUMENT, "Facilities", "Stages, suites and kit."),
    # --- deferred collections, shipped as copy pages ---
    ("/about/team", K.COLLECTION, "The Team", "Directors, producers and crew."),
    ("/about/press", K.COLLECTION, "Press & Awards", "Coverage and festival runs."),
    ("/about/journal", K.COLLECTION, "The Journal", "Notes from set."),
    # --- informational contact pages (the other two are M6 forms) ---
    ("/contact/submissions", K.DOCUMENT, "Script Submissions", "Via accredited agents."),
    ("/contact/visit", K.DOCUMENT, "Visit the Studio", "Kathmandu, Nepal."),
    # --- legal ---
    ("/legal/privacy", K.LEGAL, "Privacy Policy", "How we handle personal data."),
    ("/legal/terms", K.LEGAL, "Terms of Service", "The terms this site is provided under."),
    ("/legal/cookies", K.LEGAL, "Cookie Policy", "What we store in your browser, and why."),
    ("/legal/accessibility", K.LEGAL, "Accessibility", "Our commitments and known gaps."),
]

PLACEHOLDER_BODY = (
    "_This page has no copy yet._\n\n"
    "Replace this from the admin. The body is Markdown and is rendered "
    "client-side with raw HTML disabled."
)


class Command(BaseCommand):
    help = "Seed the 19 pages-owned routes, idempotently."

    @transaction.atomic
    def handle(self, *args, **options):
        for position, (path, kind, title, intro) in enumerate(PAGES):
            slug = path.rsplit("/", 1)[-1]
            Page.objects.update_or_create(
                path=path,
                defaults={
                    "slug": slug,
                    "kind": kind,
                    "title": title,
                    "intro": intro,
                    "position": position,
                    # Only set on creation — never overwrite an editor's copy.
                    **(
                        {}
                        if Page.objects.filter(path=path).exclude(body="").exists()
                        else {"body": PLACEHOLDER_BODY}
                    ),
                },
            )

        # The one alias: the menu and the footer both point Facilities at
        # /about/facilities; only the services featured card uses
        # /services/facilities. An alias row serves identical content with a
        # canonical_path, rather than a cross-origin redirect.
        canonical = Page.objects.get(path="/about/facilities")
        Page.objects.update_or_create(
            path="/services/facilities",
            defaults={
                "slug": "facilities",
                "kind": K.DOCUMENT,
                "title": canonical.title,
                "alias_of": canonical,
                "position": len(PAGES),
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Page.objects.count()} pages "
                f"({Page.objects.filter(alias_of__isnull=False).count()} alias)."
            )
        )
