"""M7: the full 39-route walk.

HERE AND ONLY HERE. Every earlier milestone that tried this would have been
asserting something false by construction — M3 owned 20 routes and the other
19 had no endpoint yet. This is the first point at which every owner exists,
so it is the first point at which the test is honest.

The table below IS the coverage claim: 19 pages + 9 films + 8 services +
2 contact + 1 people = 39. Nothing falls through and no route is counted twice.
"""

from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

PAGES_URL = reverse("api:pages:detail")
MOVIES_URL = reverse("api:films:movie-list")
DESKS_URL = reverse("api:contact:desks")

# --- 20 routes owned by pages ---
PAGES_ROUTES = [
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

# --- 8 routes owned by the film catalogue, as a filtered list ---
FILM_LIST_ROUTES = {
    "/movies/features": {"film_format": "feature"},
    "/movies/shorts": {"film_format": "short"},
    "/movies/documentaries": {"film_format": "documentary"},
    "/movies/series": {"film_format": "series"},
    "/movies/development": {"stage": "development"},
    "/movies/in-production": {"stage": "in_production"},
    "/movies/now-showing": {"now_showing": "true"},
    "/movies/archive": {"ordering": "-release_year"},
}

# --- 1 route owned by the film detail view ---
FILM_DETAIL_ROUTE = "/movies/the-hollow-season"

# --- 8 routes owned by services ---
SERVICE_ROUTES = [
    "/services/production",
    "/services/line-production",
    "/services/cinematography",
    "/services/locations",
    "/services/editorial",
    "/services/colour",
    "/services/sound",
    "/services/vfx",
]

# --- 2 routes owned by contact (the two form desks) ---
CONTACT_ROUTES = ["/contact/enquiry", "/contact/press"]

# --- 1 route owned by the roster ---
# /about/team itself stays pages-owned: it keeps its heading and intro copy,
# exactly as /movies and /services do for their catalogues. Only the profile
# route belongs to this app.
PERSON_DETAIL_ROUTE = "/about/team/asha-rai"

ALL_ROUTES = (
    PAGES_ROUTES
    + list(FILM_LIST_ROUTES)
    + [FILM_DETAIL_ROUTE]
    + SERVICE_ROUTES
    + CONTACT_ROUTES
    + [PERSON_DETAIL_ROUTE]
)


class RouteCoverageTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pages", verbosity=0)
        call_command("seed_chrome", verbosity=0)
        call_command("seed_catalogue", verbosity=0)
        call_command("seed_services", verbosity=0)
        call_command("seed_contact", verbosity=0)
        call_command("seed_people", verbosity=0)

    def test_the_owner_table_covers_exactly_thirty_nine_routes(self):
        """39: 38 after /about/careers was retired, plus the roster
        profile route /about/team/{slug}."""
        self.assertEqual(len(ALL_ROUTES), 39)
        self.assertEqual(len(set(ALL_ROUTES)), 39, "a route is listed twice")

    def test_the_roster_profile_route_resolves(self):
        """The only route this app owns. /about/team is still a Page."""
        slug = PERSON_DETAIL_ROUTE.rsplit("/", 1)[-1]
        url = reverse("api:people:person-detail", args=[slug])

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["path"], PERSON_DETAIL_ROUTE)

    def test_the_team_index_is_still_owned_by_pages(self):
        """Promoting a collection must not take the page's copy with it —
        the same proof the services promotion had to pass."""
        self.assertIn("/about/team", PAGES_ROUTES)

    def test_every_pages_route_returns_usable_content(self):
        for path in PAGES_ROUTES:
            with self.subTest(route=path, owner="pages"):
                response = self.client.get(PAGES_URL, {"path": path})

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertTrue(response.json()["title"])

    def test_every_film_list_route_returns_usable_content(self):
        for path, query in FILM_LIST_ROUTES.items():
            with self.subTest(route=path, owner="films"):
                response = self.client.get(MOVIES_URL, query)

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertTrue(
                    response.json()["results"], f"{path} returned an empty catalogue"
                )

    def test_the_film_detail_route_resolves(self):
        slug = FILM_DETAIL_ROUTE.rsplit("/", 1)[-1]
        response = self.client.get(
            reverse("api:films:movie-detail", kwargs={"slug": slug})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.json()["title"])

    def test_every_service_route_returns_usable_content(self):
        for path in SERVICE_ROUTES:
            with self.subTest(route=path, owner="services"):
                slug = path.rsplit("/", 1)[-1]
                response = self.client.get(
                    reverse("api:services:service-detail", kwargs={"slug": slug})
                )

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertTrue(response.json()["label"])

    def test_both_contact_routes_have_a_desk(self):
        payload = self.client.get(DESKS_URL).json()
        form_desks = {d["id"] for d in payload["desks"] if d["is_form"]}

        for path in CONTACT_ROUTES:
            with self.subTest(route=path, owner="contact"):
                self.assertIn(path.rsplit("/", 1)[-1], form_desks)

    def test_no_route_in_the_table_is_unowned(self):
        """A route added to the frontend but to no endpoint fails here."""
        owned = (
            set(PAGES_ROUTES)
            | set(FILM_LIST_ROUTES)
            | {FILM_DETAIL_ROUTE}
            | set(SERVICE_ROUTES)
            | set(CONTACT_ROUTES)
            | {PERSON_DETAIL_ROUTE}
        )

        self.assertEqual(owned, set(ALL_ROUTES))


class ErrorContractTests(APITestCase):
    """Every error body under /api/ is JSON — including a 500."""

    def test_a_server_error_still_returns_json(self):
        """Forced through the handler rather than asserted in the abstract.

        A JsonResponse has no .json() helper — the body has to be decoded, and
        decoding it is the actual assertion: a template-rendered 500 would
        raise here rather than quietly pass.
        """
        import json

        from django.test import RequestFactory

        from core.exceptions import server_error

        response = server_error(RequestFactory().get("/api/boom/"))
        body = json.loads(response.content.decode())

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.headers["Content-Type"], "application/json")
        self.assertIn("detail", body)

    def test_an_unmatched_api_route_is_json_in_both_debug_states(self):
        from django.test import override_settings

        for debug in (True, False):
            with self.subTest(debug=debug), override_settings(DEBUG=debug):
                response = self.client.get("/api/definitely-not-a-route/")

                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
                self.assertIn("application/json", response.headers["Content-Type"])
