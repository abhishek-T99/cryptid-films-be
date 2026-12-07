"""M5: the proof that deferring a collection is reversible.

The argument for shipping Team, Press and Journal as copy pages is
that promoting one later costs nothing. This milestone promotes Services —
the one whose content already existed verbatim — and the M2 and M3 gates
still pass. That is the whole argument, made concrete.
"""

from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from services.models import ServiceBucket, ServiceOffering

# From the HREFs in the navigation module, not from the link ids. The first
# link is {id: 'full-service', href: '/services/production'} — transcribing
# the id would produce /services/full-service, which is not a real route.
EXPECTED_SLUGS = {
    "production",
    "line-production",
    "cinematography",
    "locations",
    "editorial",
    "colour",
    "sound",
    "vfx",
}

LIST_URL = reverse("api:services:service-list")


class ServiceCatalogueTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_services", verbosity=0)

    def test_the_eight_slugs_are_exactly_the_route_segments(self):
        self.assertEqual(
            set(ServiceOffering.objects.values_list("slug", flat=True)),
            EXPECTED_SLUGS,
        )

    def test_slugs_come_from_hrefs_not_link_ids(self):
        """The specific defect: 'full-service' is an id, 'production' a route."""
        self.assertTrue(ServiceOffering.objects.filter(slug="production").exists())
        self.assertFalse(ServiceOffering.objects.filter(slug="full-service").exists())

    def test_every_service_route_resolves(self):
        for slug in sorted(EXPECTED_SLUGS):
            with self.subTest(slug=slug):
                response = self.client.get(
                    reverse("api:services:service-detail", kwargs={"slug": slug})
                )

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertTrue(response.json()["label"])

    def test_the_list_is_not_enveloped(self):
        """Eight rows never need pagination."""
        payload = self.client.get(LIST_URL).json()

        self.assertIsInstance(payload, list)
        self.assertEqual(len(payload), 8)

    def test_offerings_come_back_in_authored_order(self):
        payload = self.client.get(LIST_URL).json()

        self.assertEqual(payload[0]["slug"], "production")
        self.assertEqual(payload[-1]["slug"], "vfx")

    def test_bucket_filter_splits_them_four_and_four(self):
        production = self.client.get(LIST_URL, {"bucket": "production"}).json()
        post = self.client.get(LIST_URL, {"bucket": "post"}).json()

        self.assertEqual(len(production), 4)
        self.assertEqual(len(post), 4)

    def test_each_offering_carries_its_bucket(self):
        payload = self.client.get(LIST_URL).json()

        for row in payload:
            self.assertIn(row["bucket"]["id"], {"production", "post"})

    def test_every_offering_carries_body_copy(self):
        """This used to assert the opposite.

        The seed shipped `body` empty on all eight rows, on the grounds that
        no long-form service copy existed in the repo and inventing it was
        not a backend task. It now seeds SCAFFOLDING copy instead, so the
        page can be judged against something shaped like the real thing —
        still an editor's job to replace, but no longer a blank.
        """
        for offering in ServiceOffering.objects.all():
            with self.subTest(slug=offering.slug):
                self.assertTrue(offering.body)

    def test_seeded_copy_is_plain_text_not_markdown(self):
        """`body` is rendered as plain text today — react-markdown is still
        on the open list — so a "## heading" in the seed would show its
        hashes to a visitor. Placeholder copy has to render the way real
        copy will, or it demonstrates nothing."""
        for offering in ServiceOffering.objects.all():
            with self.subTest(slug=offering.slug):
                for line in offering.body.splitlines():
                    self.assertFalse(
                        line.startswith(("#", "- ", "* ", "> ")),
                        f"markdown syntax in {offering.slug}: {line[:40]!r}",
                    )

    def test_summaries_match_the_menu_one_liners(self):
        colour = ServiceOffering.objects.get(slug="colour")

        self.assertEqual(colour.label, "Colour & Finishing")
        self.assertEqual(colour.summary, "Grading suite and mastering")

    def test_unpublished_offerings_are_hidden(self):
        offering = ServiceOffering.objects.get(slug="sound")
        offering.is_published = False
        offering.save()

        payload = self.client.get(LIST_URL).json()

        self.assertNotIn("sound", {row["slug"] for row in payload})

    def test_unknown_slug_is_a_json_404(self):
        response = self.client.get(
            reverse("api:services:service-detail", kwargs={"slug": "no-such-service"})
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("application/json", response.headers["Content-Type"])


class PromotionProofTests(APITestCase):
    """Promoting a collection must break no existing route or payload."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_pages", verbosity=0)
        call_command("seed_chrome", verbosity=0)
        call_command("seed_services", verbosity=0)

    def test_the_section_root_is_still_a_page(self):
        """/services stays a Page; only its eight children are promoted."""
        response = self.client.get(f"{reverse('api:pages:detail')}?path=/services")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["title"], "Our Services")

    def test_the_facilities_alias_still_resolves(self):
        """/services/facilities is a Page alias, not a service offering."""
        response = self.client.get(
            f"{reverse('api:pages:detail')}?path=/services/facilities"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["canonical_path"], "/about/facilities")

    def test_per_placement_labels_survive(self):
        """The footer says "Post-Production"; the menu says "Editorial".

        Both point at /services/editorial. The label lives on the link, not on
        the offering, so promoting the collection cannot flatten them.
        """
        payload = self.client.get(reverse("api:chrome:footer")).json()
        services_column = next(c for c in payload["columns"] if c["id"] == "services")
        post = next(link for link in services_column["links"] if link["id"] == "post")

        self.assertEqual(post["label"], "Post-Production")
        self.assertEqual(post["href"], "/services/editorial")

        nav = self.client.get(reverse("api:chrome:navigation")).json()
        menu_item = next(i for i in nav["menu"] if i["id"] == "services")
        editorial = next(
            link
            for group in menu_item["groups"]
            for link in group["links"]
            if link["id"] == "editorial"
        )
        self.assertEqual(editorial["label"], "Editorial")


class SeedIdempotencyTests(APITestCase):
    def test_seeding_twice_changes_no_row_counts(self):
        call_command("seed_services", verbosity=0)
        before = (ServiceBucket.objects.count(), ServiceOffering.objects.count())

        call_command("seed_services", verbosity=0)

        self.assertEqual(
            (ServiceBucket.objects.count(), ServiceOffering.objects.count()), before
        )
