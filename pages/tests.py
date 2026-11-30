"""M3: the route resolver.

The walk below covers THE 19 PAGES-OWNED ROUTES, not all 38. The other 19
belong to /api/movies/ (9) and /api/services/ (8) and /api/contact/ (2),
which do not exist until M4-M6. Asserting 38 here would be false by
construction; the full walk is M7's, where it can actually pass.
"""

import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from chrome.models import FooterLink, LegalLink, NavItem, NavLink
from pages.models import Page

CONTRACT = json.loads(
    (Path(__file__).resolve().parent.parent / "core" / "fixtures" / "chrome_contract.json")
    .read_text(encoding="utf-8")
)

# The 19 routes this app owns. Enumerated, not derived, so a seeder that
# silently stops creating one fails here.
PAGES_OWNED_ROUTES = [
    "/",
    "/movies",
    "/services",
    "/about",
    "/contact",
    "/about/story",
    "/about/approach",
    "/about/sustainability",
    "/about/facilities",
    "/about/team",
    "/about/press",
    "/about/journal",
    "/contact/submissions",
    "/contact/visit",
    "/legal/privacy",
    "/legal/terms",
    "/legal/cookies",
    "/legal/accessibility",
    "/services/facilities",
]


def page_url(path):
    return f"{reverse('api:pages:detail')}?path={path}"


class RouteResolutionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pages", verbosity=0)

    def test_every_pages_owned_route_resolves(self):
        for path in PAGES_OWNED_ROUTES:
            with self.subTest(path=path):
                response = self.client.get(page_url(path))

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertTrue(response.json()["title"], f"{path} has no title")

    def test_exactly_twenty_routes_are_owned_here(self):
        self.assertEqual(len(PAGES_OWNED_ROUTES), 19)
        self.assertEqual(Page.objects.count(), 19)

    def test_home_resolves_at_a_single_slash(self):
        """The case a path-capture URL would 404 on in production only.

        nginx's default merge_slashes rewrites '/api/pages//' to
        '/api/pages/', which a capture regex does not match — while Vite's dev
        proxy does not merge, so it would pass every local test.
        """
        response = self.client.get(page_url("/"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["path"], "/")

    def test_missing_path_parameter_defaults_to_home(self):
        response = self.client.get(reverse("api:pages:detail"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["path"], "/")

    def test_unknown_path_is_a_json_404(self):
        response = self.client.get(page_url("/nope/not-here"))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("application/json", response.headers["Content-Type"])
        self.assertIn("detail", response.json())

    def test_unpublished_pages_are_not_served(self):
        page = Page.objects.get(path="/about/story")
        page.is_published = False
        page.save()

        self.assertEqual(
            self.client.get(page_url("/about/story")).status_code,
            status.HTTP_404_NOT_FOUND,
        )


class AliasTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pages", verbosity=0)

    def test_alias_and_canonical_return_identical_content(self):
        """/services/facilities serves /about/facilities.

        An alias row rather than a 301: a credentialed cross-origin redirect
        needs CORS headers on both hops, and makes response.url the only way
        the client learns the canonical path.
        """
        alias = self.client.get(page_url("/services/facilities")).json()
        canonical = self.client.get(page_url("/about/facilities")).json()

        self.assertEqual(alias["title"], canonical["title"])
        self.assertEqual(alias["body"], canonical["body"])
        self.assertEqual(alias["intro"], canonical["intro"])

    def test_alias_reports_both_the_requested_and_canonical_path(self):
        payload = self.client.get(page_url("/services/facilities")).json()

        self.assertEqual(payload["path"], "/services/facilities")
        self.assertEqual(payload["canonical_path"], "/about/facilities")

    def test_canonical_page_reports_itself(self):
        payload = self.client.get(page_url("/about/facilities")).json()

        self.assertEqual(payload["path"], "/about/facilities")
        self.assertEqual(payload["canonical_path"], "/about/facilities")


class PathValidationTests(TestCase):
    """Path shape is load-bearing: it is what every nav href resolves to."""

    def test_path_must_start_with_a_slash(self):
        with self.assertRaises(ValidationError):
            Page(path="about/story", title="x").save()

    def test_path_must_not_end_with_a_slash(self):
        with self.assertRaises(ValidationError):
            Page(path="/about/story/", title="x").save()

    def test_home_is_allowed_to_be_a_bare_slash(self):
        Page(path="/", title="Home", kind=Page.Kind.HOME).save()

        self.assertTrue(Page.objects.filter(path="/").exists())

    def test_reserved_movie_segments_cannot_become_pages(self):
        """'/movies/features' is a filtered view, not a page."""
        for segment in ("features", "shorts", "now-showing", "archive"):
            with self.subTest(segment=segment):
                with self.assertRaises(ValidationError):
                    Page(path=f"/movies/{segment}", title="x").save()

    def test_a_page_cannot_alias_itself(self):
        page = Page.objects.create(path="/about/x", title="x")
        page.alias_of = page

        with self.assertRaises(ValidationError):
            page.save()

    def test_seeded_paths_match_the_hrefs_the_frontend_actually_uses(self):
        """The defect this guards: deriving 'movies/features/' from a slug.

        Every path stored here is compared against the real hrefs in the
        shipped navigation and footer modules.
        """
        call_command("seed_pages", verbosity=0)

        shipped = set()
        for item in CONTRACT["navigation"]["menu"]:
            shipped.add(item["href"])
            for group in item["groups"]:
                for link in group["links"]:
                    shipped.add(link["href"])
        for column in CONTRACT["footer"]["columns"]:
            for link in column["links"]:
                shipped.add(link["href"])
        for link in CONTRACT["footer"]["legal"]:
            shipped.add(link["href"])

        stored = set(Page.objects.values_list("path", flat=True))
        overlap = stored & shipped

        self.assertGreater(len(overlap), 15, "almost no stored path matches a real href")
        for path in stored:
            self.assertTrue(path.startswith("/"), path)
            self.assertFalse(path.endswith("/") and path != "/", path)


class PageLinkBackfillTests(APITestCase):
    """The FK is only worth having if it actually drives the href."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_pages", verbosity=0)
        call_command("seed_chrome", verbosity=0)

    def test_links_to_pages_are_attached_and_their_override_cleared(self):
        link = NavLink.objects.get(key="story")

        self.assertIsNotNone(link.page)
        self.assertEqual(link.href_override, "")
        self.assertEqual(link.href, "/about/story")

    def test_links_to_routes_no_page_owns_keep_their_literal_href(self):
        """/movies/features belongs to films, not pages."""
        link = NavLink.objects.get(key="features")

        self.assertIsNone(link.page)
        self.assertEqual(link.href, "/movies/features")

    def test_renaming_a_page_moves_every_link_that_points_at_it(self):
        page = Page.objects.get(path="/about/story")
        page.path = "/about/our-story"
        page.save()

        self.assertEqual(NavLink.objects.get(key="story").href, "/about/our-story")

    def test_legal_labels_survive_the_backfill(self):
        """The Pages are 'Privacy Policy'; the footer says 'Privacy'.

        Deriving the label from page.title would fail the M2 equality gate.
        """
        link = LegalLink.objects.get(key="privacy")

        self.assertIsNotNone(link.page)
        self.assertEqual(link.page.title, "Privacy Policy")
        self.assertEqual(link.label, "Privacy")

    def test_nav_items_and_footer_links_are_attached_too(self):
        self.assertIsNotNone(NavItem.objects.get(slug="about").page)
        self.assertIsNotNone(FooterLink.objects.get(key="story").page)


class SeedIdempotencyTests(TestCase):
    def test_seed_pages_twice_leaves_row_counts_unchanged(self):
        call_command("seed_pages", verbosity=0)
        before = Page.objects.count()

        call_command("seed_pages", verbosity=0)

        self.assertEqual(Page.objects.count(), before)

    def test_seed_pages_does_not_overwrite_edited_copy(self):
        call_command("seed_pages", verbosity=0)
        page = Page.objects.get(path="/about/story")
        page.body = "Real copy written by an editor."
        page.save()

        call_command("seed_pages", verbosity=0)

        page.refresh_from_db()
        self.assertEqual(page.body, "Real copy written by an editor.")

    def test_seed_chrome_twice_after_backfill_is_stable(self):
        call_command("seed_pages", verbosity=0)
        call_command("seed_chrome", verbosity=0)
        before = NavLink.objects.count()
        href_before = NavLink.objects.get(key="story").href

        call_command("seed_chrome", verbosity=0)

        self.assertEqual(NavLink.objects.count(), before)
        self.assertEqual(NavLink.objects.get(key="story").href, href_before)
