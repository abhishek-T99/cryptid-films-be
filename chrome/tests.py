"""M2: the two frozen payloads.

The centrepiece is `ChromeContractTests` — deep equality against
`core/fixtures/chrome_contract.json`, which was dumped from the shipped
frontend modules. Those modules are already consumed by built components, so
any drift here is a visible break on the site, not a refactor.

What this gate does and does NOT prove: it proves the BACKEND still emits the
captured shape. It cannot prove the frontend still consumes that shape — the
two repos have separate CI. Re-dump the fixture whenever the contract changes
on purpose (see cryptid-films-fe/scripts/dump-chrome-contract.mjs).
"""

import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.db import connection
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from chrome.models import (
    FooterColumn,
    FooterLink,
    LegalLink,
    NavFeature,
    NavGroup,
    NavItem,
    NavLink,
    SiteSettings,
    SocialLink,
)

CONTRACT_PATH = Path(__file__).resolve().parent.parent / "core" / "fixtures" / "chrome_contract.json"
CONTRACT = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))

# Measured on the seeded tree (5 and 7), pinned at measured + 2. These are
# CEILINGS, asserted with assertLessEqual — assertNumQueries asserts exact
# equality, which would fail on any deliberate change however small, and so
# gets edited away rather than investigated.
NAVIGATION_QUERY_CEILING = 7
FOOTER_QUERY_CEILING = 9


def blank_srcs(node):
    """Replace every image `src` with a sentinel.

    EXCEPTION 1 of exactly two. `src` is the one value that legitimately
    differs from the shipped module once a file is uploaded — it becomes an
    absolute URL on the API host. Its value is asserted separately.
    """
    if isinstance(node, dict):
        return {k: ("<SRC>" if k == "src" else blank_srcs(v)) for k, v in node.items()}
    if isinstance(node, list):
        return [blank_srcs(item) for item in node]
    return node


class ChromeContractTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_chrome", verbosity=0)

    def test_navigation_matches_the_frozen_contract(self):
        response = self.client.get(reverse("api:chrome:navigation"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            blank_srcs(response.json()),
            blank_srcs(CONTRACT["navigation"]),
        )

    def test_footer_matches_the_frozen_contract(self):
        """EXCEPTION 2 of two: the additive `brand` key.

        Footer.jsx imports brand from the navigation module today. Duplicating
        four fields into this payload removes a cross-endpoint render
        dependency, and a JS destructure ignores the extra key.
        """
        payload = self.client.get(reverse("api:chrome:footer")).json()

        brand = payload.pop("brand")
        expected = dict(CONTRACT["footer"])
        expected.pop("brand")

        self.assertEqual(blank_srcs(payload), blank_srcs(expected))
        # The additive key is not unchecked — it must equal the nav fixture's.
        self.assertEqual(
            blank_srcs(brand), blank_srcs(CONTRACT["navigation"]["brand"])
        )

    def test_image_src_is_the_shipped_path_until_a_file_is_uploaded(self):
        """The other half of exception 1: the sentinel is not a free pass."""
        payload = self.client.get(reverse("api:chrome:navigation")).json()

        self.assertEqual(payload["brand"]["logo"]["src"], "/logo-mark.png")

        # No menu ships a featured card any more, so the loop below would pass
        # vacuously. Assert that explicitly rather than let an empty list look
        # like a satisfied assertion.
        featured = [item for item in payload["menu"] if item["featured"]]
        self.assertEqual(featured, [])

    def test_neither_payload_is_wrapped_in_a_pagination_envelope(self):
        """A generic view would add these even with pagination_class = None."""
        for name in ("api:chrome:navigation", "api:chrome:footer"):
            payload = self.client.get(reverse(name)).json()
            for key in ("count", "results", "next", "previous"):
                self.assertNotIn(key, payload, f"{name} leaked {key}")

    def test_absent_featured_serializes_as_null(self):
        """MegaPanel.jsx branches its column count on this being falsy, so the
        key has to be present and null rather than missing."""
        payload = self.client.get(reverse("api:chrome:navigation")).json()
        featured = {item["id"]: item["featured"] for item in payload["menu"]}

        self.assertEqual(set(featured), {"movies", "services", "about", "contact"})
        for item_id, card in featured.items():
            with self.subTest(item=item_id):
                self.assertIsNone(card)

    def test_social_icons_are_all_names_the_component_defines(self):
        """An unknown name renders nothing — SocialIcon.jsx returns null."""
        payload = self.client.get(reverse("api:chrome:footer")).json()
        known = {"instagram", "youtube", "vimeo", "letterboxd", "linkedin", "x"}

        for entry in payload["social"]:
            self.assertIn(entry["icon"], known)

    def test_address_is_a_list_of_plain_strings(self):
        """Footer.jsx maps over these directly and uses each as a React key."""
        payload = self.client.get(reverse("api:chrome:footer")).json()

        self.assertTrue(all(isinstance(x, str) for x in payload["studio"]["address"]))
        self.assertEqual(
            len(set(payload["studio"]["address"])),
            len(payload["studio"]["address"]),
            "duplicate address lines would collide as React keys",
        )


class ChromeCachingTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        # seed_pages FIRST so the link page FKs are attached. Without them
        # every href falls back to its literal override and the query-ceiling
        # tests below pass vacuously — which is exactly how an N+1 through
        # `page.path` survived into M4 unnoticed.
        call_command("seed_pages", verbosity=0)
        call_command("seed_chrome", verbosity=0)

    def test_navigation_seeds_the_csrf_cookie(self):
        response = self.client.get(reverse("api:chrome:navigation"))

        self.assertIn("csrftoken", response.cookies)

    def test_revalidated_304_still_sets_the_csrf_cookie(self):
        """This test is the only thing holding the decorator order in place.

        `ensure_csrf_cookie` must wrap `condition()`, not the other way round.
        With condition() outermost the 304 carries no Set-Cookie, and a client
        whose token has expired can never obtain a new one here — the contact
        form then fails with no visible cause.
        """
        first = self.client.get(reverse("api:chrome:navigation"))
        etag = first["ETag"]

        second = self.client.get(
            reverse("api:chrome:navigation"), headers={"if-none-match": etag}
        )

        self.assertEqual(second.status_code, status.HTTP_304_NOT_MODIFIED)
        self.assertIn(
            "csrftoken",
            second.cookies,
            "304 dropped the CSRF cookie — ensure_csrf_cookie is no longer outermost",
        )

    def test_a_chrome_edit_invalidates_the_etag(self):
        etag = self.client.get(reverse("api:chrome:navigation"))["ETag"]

        link = SocialLink.objects.first()
        link.handle = "@changed"
        link.save()

        response = self.client.get(
            reverse("api:chrome:navigation"), headers={"if-none-match": etag}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_responses_are_private_and_revalidated(self):
        """`private` because the csrftoken cookie rides along with it."""
        response = self.client.get(reverse("api:chrome:footer"))

        self.assertEqual(response["Cache-Control"], "private, no-cache")

    def test_navigation_stays_under_its_query_ceiling(self):
        with CaptureQueriesContext(connection) as captured:
            self.client.get(reverse("api:chrome:navigation"))

        self.assertLessEqual(
            len(captured), NAVIGATION_QUERY_CEILING,
            f"navigation ran {len(captured)} queries — an N+1 crept in",
        )

    def test_footer_stays_under_its_query_ceiling(self):
        with CaptureQueriesContext(connection) as captured:
            self.client.get(reverse("api:chrome:footer"))

        self.assertLessEqual(
            len(captured), FOOTER_QUERY_CEILING,
            f"footer ran {len(captured)} queries — an N+1 crept in",
        )


class SeedIdempotencyTests(APITestCase):
    """M3 runs seed_chrome a second time to attach Page foreign keys."""

    def test_seeding_twice_changes_no_row_counts(self):
        call_command("seed_chrome", verbosity=0)
        before = {
            model.__name__: model.objects.count()
            for model in (
                NavItem, NavGroup, NavLink, NavFeature,
                FooterColumn, FooterLink, SocialLink, LegalLink,
            )
        }

        call_command("seed_chrome", verbosity=0)
        after = {
            model.__name__: model.objects.count()
            for model in (
                NavItem, NavGroup, NavLink, NavFeature,
                FooterColumn, FooterLink, SocialLink, LegalLink,
            )
        }

        self.assertEqual(before, after)
        self.assertEqual(SiteSettings.objects.count(), 1)

    def test_contract_still_holds_after_a_second_seed(self):
        call_command("seed_chrome", verbosity=0)
        call_command("seed_chrome", verbosity=0)

        payload = self.client.get(reverse("api:chrome:navigation")).json()

        self.assertEqual(blank_srcs(payload), blank_srcs(CONTRACT["navigation"]))


class SiteSettingsValidationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_chrome", verbosity=0)

    def test_blank_phone_is_rejected(self):
        """Footer.jsx builds a tel: href from this; empty is a browser error."""
        settings_row = SiteSettings.load()
        settings_row.studio_phone = "   "

        with self.assertRaises(ValidationError):
            settings_row.full_clean()

    def test_a_second_site_settings_row_cannot_be_created(self):
        """Loudly, not silently.

        save() forces pk=1, so a second create() collides on the primary key.
        Failing is the right outcome: silently updating would let a stray
        create() overwrite the live brand, CTA and studio details with
        whatever placeholder values the caller passed.
        """
        existing = SiteSettings.load()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SiteSettings.objects.create(
                    brand_logo=existing.brand_logo,
                    cta_label="x", cta_href="/x",
                    promo_eyebrow="x", promo_title="x",
                    promo_link_label="x", promo_link_href="/x",
                    studio_name="x", studio_blurb="x",
                    studio_email="x@example.com", studio_phone="+1",
                )

        self.assertEqual(SiteSettings.objects.count(), 1)
        self.assertEqual(SiteSettings.load().cta_label, existing.cta_label)
