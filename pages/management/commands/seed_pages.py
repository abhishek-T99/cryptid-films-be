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

# Dummy prose, so the UI can be judged against something shaped like real
# copy rather than against a note to the developer.
#
# PLAIN PARAGRAPHS, NO MARKDOWN SYNTAX. The frontend still renders these as
# plain text — react-markdown is on the open list — so a "## heading" here
# would show its hashes to a visitor. Copy that demonstrates the UI has to
# render the way real copy will.
#
# The four legal pages open with the word PLACEHOLDER on purpose. They carry
# actual obligations, and dummy text that reads as finished is worse here
# than dummy text that admits what it is.
BODIES = {'/about/story': 'Cryptid Films was started in 2014 in a rented room in Jhamsikhel, by a director who could not get a documentary finished and a producer who could not stop finishing things.\n\nThe first year was contract work: corporate films, two weddings, and a tourism board spot nobody involved will discuss. The second year paid for a camera. The third paid for the first feature.\n\nWe have stayed small on purpose. Every film the studio has made was crewed by people who had made the one before it, and that continuity is the only production method we would defend in public.',
    '/about/approach': 'We develop slowly and shoot fast. A Cryptid script spends between one and three years in draft, and then between four and seven weeks on location.\n\nWe work with available light wherever the schedule allows it, which means the day is organised around the sun rather than the other way round. Crews are small, usually under twenty on the floor.\n\nWe finish in-house. Picture, sound and grade all happen in the same building as development, and the editor is usually in the room during the shoot.',
    '/about/sustainability': 'Production is a wasteful business and we have not solved that. What follows is what we currently do, not a claim to have finished.\n\nWe hire locally on every shoot, which cuts travel more than any other single decision available to us. Crew and cast are housed in the communities we film in rather than bussed from the capital.\n\nSets are built from reclaimed material where the design allows it, and struck back into the supply they came from. We have not flown a crew internationally since 2022.',
    '/about/facilities': 'The studio occupies two floors in Jhamsikhel, Lalitpur.\n\nDownstairs is a single stage of about three hundred square metres with a twelve-metre cyclorama, a lighting grid, and a loading door wide enough for a vehicle. It is available to other productions between our own shoots.\n\nUpstairs is post: two offline suites, a grading theatre calibrated for HDR, and a 5.1 mix room. The kit store runs to three camera packages, a small grip truck and more lenses than anyone will admit to having bought.',
    '/about/press': "For interviews, screeners, stills and press accreditation, contact the press desk and someone will come back to you within two working days.\n\nHigh-resolution stills and approved artwork for every released title are available on request. We do not release unit photography from productions still in post.\n\nA full festival and awards record for each film is listed on that film's own page.", '/about/journal': 'Notes from set, written by whoever had the time.\n\nThe journal runs irregularly and makes no promises about frequency. It is mostly process: why a scene was cut, what a location cost in hours, which piece of equipment finally failed.\n\nPosts are archived here as they are written.',
    '/contact/submissions': 'We read scripts submitted through accredited agents only.\n\nThis is not a comment on unrepresented writers. It is a practical limit: the studio has no reader, and material that arrives unsolicited sits unread, which is worse than declining it.\n\nIf you are represented, have your agent write to the submissions desk with a logline and a one-page synopsis. We do not accept full scripts on first contact.',
    '/contact/visit': 'The studio is in Jhamsikhel, Lalitpur, about twenty minutes from central Kathmandu outside of rush hour.\n\nVisits are by appointment. The stage is often in use and the post suites almost always are, so turning up unannounced generally means standing in reception.\n\nWrite ahead and we will find an hour that works.',
    '/legal/privacy': "PLACEHOLDER. This page needs a real privacy policy written or reviewed by someone qualified, and the text below is not one.\n\nThis site collects what you type into its contact forms: your name, your email address, your message, and the desk you sent it to. It stores a one-way hash of your IP address and your browser's user agent string alongside that, to make abuse of the form traceable without retaining the address itself.\n\nEnquiries are kept until they are dealt with and for a period afterwards. The site sets a session cookie and a CSRF token cookie, both strictly necessary, and runs no analytics and no advertising trackers.", '/legal/terms': 'PLACEHOLDER. Replace with terms drafted or reviewed by someone qualified before this site goes live.\n\nThe content of this site, including all film stills, artwork, trailers and written material, belongs to Cryptid Films or to its licensors and may not be reproduced without permission.\n\nNothing on this site is an offer, and film release dates and production stages are subject to change without notice.',
    '/legal/cookies': 'PLACEHOLDER. Replace with a real cookie policy before launch.\n\nThis site sets two cookies, both strictly necessary and neither used for tracking. A session cookie identifies you while you are signed in to the content management system. A CSRF token cookie is what allows the contact form to verify that a submission came from this site.\n\nNo analytics, advertising or third-party tracking cookies are set. Embedded trailers are served through privacy-preserving players that set nothing until you press play.',
    '/legal/accessibility': 'PLACEHOLDER. Replace with a real accessibility statement, and with the findings of an actual audit, before launch.\n\nThis site is built to meet WCAG 2.2 AA. Text contrast is checked against its measured background rather than assumed, the carousel stops advancing under a reduced-motion preference, and every control that is hidden from view is also removed from the tab order.\n\nKnown gaps: page body copy is not yet rendered as rich text, and no independent audit has been carried out. If something here does not work for you, write to the studio and say so.',
    '/': 'Cryptid Films is a production studio in Lalitpur, Nepal, working across features, short films and documentary.\n\nWe develop our own slate and take on production and post for other studios and brands.',
    '/about': 'The studio, how it works, and the people who make up the crew.'}

# Section roots that render a catalogue below the intro get no body at all:
# /movies and /services already show their own contents, and a paragraph
# above them would be noise. An empty body renders nothing, by design.
NO_BODY = {"/movies", "/services", "/contact", "/services/facilities"}


def body_for(path):
    return BODIES.get(path, "")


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
                        if Page.objects.filter(path=path)
                        .exclude(body="")
                        .exclude(body__startswith="_This page has no copy yet")
                        .exists()
                        else {"body": body_for(path)}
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
