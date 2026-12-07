"""M0 foundations: the primitives every later milestone assumes.

Kept apart from core/tests.py, which covers the health endpoint and the API
docs. Django's default discovery pattern is `test*.py`, so this is collected
without any configuration.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management import call_command
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.settings import api_settings
from rest_framework.test import APIClient, APITestCase

from core.signing import (
    MAX_AGE_SECONDS,
    SubmissionTokenError,
    issue_submission_token,
    verify_submission_token,
)

CSRF_PROBE = "/api/__csrf_probe__/"
THROTTLE_PROBE = "/api/__throttle_probe__/"


class JsonErrorContractTests(APITestCase):
    """Every response under /api/ is JSON, error responses included.

    `src/lib/api.js` parses every body as JSON. An HTML error page throws a
    SyntaxError that bypasses ApiError entirely, so the client sees a crash
    rather than a status code.
    """

    def test_unmatched_api_url_is_json_with_debug_on(self):
        """The case that actually bites during development.

        `handler404` is bypassed while DEBUG is on — Django renders
        technical_404_response, which is HTML. The project's own .env sets
        DJANGO_DEBUG=True, so without a real view matching the URL every API
        404 would be HTML for the whole of development.
        """
        with override_settings(DEBUG=True):
            response = self.client.get("/api/nope/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("application/json", response.headers["Content-Type"])
        self.assertIn("detail", response.json())

    def test_unmatched_api_url_is_json_with_debug_off(self):
        with override_settings(DEBUG=False):
            response = self.client.get("/api/nope/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("application/json", response.headers["Content-Type"])

    def test_drf_errors_keep_their_status_code(self):
        """The handler normalises the body shape, never the status."""
        response = self.client.post(reverse("api:core:health"), {})

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertIn("application/json", response.headers["Content-Type"])
        self.assertIn("detail", response.json())


@override_settings(ROOT_URLCONF="core.tests_urls")
class CsrfProtectedPermissionTests(APITestCase):
    """`CsrfProtected` must reject an anonymous unsafe request.

    DRF's SessionAuthentication only enforces CSRF for an already-authenticated
    session, and APIView.as_view() is csrf_exempt — so without this permission
    class an anonymous POST reaches the view with no CSRF check at all. That is
    exactly the shape of the public contact form.
    """

    def test_anonymous_post_without_token_is_rejected_as_json(self):
        client = APIClient(enforce_csrf_checks=True)

        response = client.post(CSRF_PROBE, {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("application/json", response.headers["Content-Type"])
        self.assertIn("detail", response.json())

    def test_anonymous_post_with_token_is_allowed(self):
        client = APIClient(enforce_csrf_checks=True)
        # /api/health/ is the CSRF seed: it carries @ensure_csrf_cookie.
        token = client.get(reverse("api:core:health")).cookies["csrftoken"].value

        response = client.post(
            CSRF_PROBE, {}, format="json", headers={"x-csrftoken": token}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_safe_methods_are_not_challenged(self):
        client = APIClient(enforce_csrf_checks=True)

        response = client.get(CSRF_PROBE)

        self.assertEqual(response.status_code, status.HTTP_200_OK)


@override_settings(
    ROOT_URLCONF="core.tests_urls",
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "throttle-tests",
        }
    },
)
class ThrottleTests(APITestCase):
    """The scoped rate limit must not be defeatable by a forged header."""

    def setUp(self):
        cache.clear()

    def test_forged_x_forwarded_for_does_not_reset_the_bucket(self):
        """With NUM_PROXIES=0, DRF identifies clients by REMOTE_ADDR.

        Left unset, api_settings.NUM_PROXIES is None and DRF trusts the whole
        X-Forwarded-For header verbatim — a fresh value per request would mint
        a new bucket every time and the limit would never fire.
        """
        statuses = []
        for i in range(7):
            response = self.client.post(
                THROTTLE_PROBE,
                {},
                format="json",
                headers={"x-forwarded-for": f"203.0.113.{i}"},
            )
            statuses.append(response.status_code)

        self.assertIn(
            status.HTTP_429_TOO_MANY_REQUESTS,
            statuses,
            f"forged X-Forwarded-For bypassed the limit: {statuses}",
        )
        self.assertEqual(statuses.count(status.HTTP_200_OK), 5)

    def test_throttle_is_inert_on_views_without_a_scope(self):
        """ScopedRateThrottle must not touch any existing endpoint."""
        for _ in range(10):
            response = self.client.get(reverse("api:core:health"))
            self.assertEqual(response.status_code, status.HTTP_200_OK)


class SubmissionTokenTests(APITestCase):
    """Origin-independent protection for the public write path."""

    def test_round_trip_returns_elapsed_seconds(self):
        issued = timezone.now()
        token = issue_submission_token(issued)

        elapsed = verify_submission_token(token, now=issued + timedelta(seconds=30))

        self.assertAlmostEqual(elapsed, 30, delta=1)

    def test_submission_completed_too_fast_is_rejected(self):
        issued = timezone.now()
        token = issue_submission_token(issued)

        with self.assertRaises(SubmissionTokenError):
            verify_submission_token(token, now=issued + timedelta(seconds=0.5))

    def test_expired_token_is_rejected(self):
        """Expiry comes from the signer's own timestamp, not from the payload.

        Backdating `iat` deliberately does NOT expire a token — that is the
        point of signing the time rather than trusting it — so the window is
        narrowed instead.
        """
        token = issue_submission_token(timezone.now())

        with self.assertRaises(SubmissionTokenError):
            verify_submission_token(token, now=timezone.now(), max_age=-1)

    def test_backdated_payload_does_not_expire_a_fresh_token(self):
        """A forged `iat` cannot age a token out, only make it look slower."""
        stale = timezone.now() - timedelta(seconds=MAX_AGE_SECONDS + 60)
        token = issue_submission_token(stale)

        elapsed = verify_submission_token(token, now=timezone.now())

        self.assertGreater(elapsed, MAX_AGE_SECONDS)

    def test_tampered_token_is_rejected(self):
        with self.assertRaises(SubmissionTokenError):
            verify_submission_token("not-a-real-token", now=timezone.now())

    def test_missing_token_is_rejected(self):
        with self.assertRaises(SubmissionTokenError):
            verify_submission_token("", now=timezone.now())


class SettingsNoOpTests(APITestCase):
    """Two settings every original proposal wanted to "fix".

    Both are already correct, and changing either would be a regression. Pinned
    so the next person to read a migration guide does not re-add them.
    """

    def test_media_url_is_already_slash_prefixed(self):
        # Routed through _add_script_prefix, so hardcoding the slash would
        # break a deploy under a SCRIPT_NAME subpath.
        self.assertEqual(settings.MEDIA_URL, "/media/")

    def test_default_auto_field_is_already_bigautofield(self):
        self.assertEqual(settings.DEFAULT_AUTO_FIELD, "django.db.models.BigAutoField")

    def test_cache_is_shared_across_processes(self):
        # LocMemCache is per-process: a "5/hour" limit becomes 5xN/hour across
        # N workers, and resets on every reload.
        self.assertEqual(
            settings.CACHES["default"]["BACKEND"],
            "django.core.cache.backends.filebased.FileBasedCache",
        )

    def test_num_proxies_is_set_explicitly(self):
        self.assertIsNotNone(
            api_settings.NUM_PROXIES,
            "NUM_PROXIES unset means DRF trusts X-Forwarded-For verbatim",
        )

class SeededCopyTests(TestCase):
    """Nothing seeded may contain a literal backslash.

    Written after one did. A patch script wrote an escaped backslash inside an ordinary
    Python string, so the value held a BACKSLASH and an n rather than a
    newline, and thirteen page bodies went into the database with the escape
    showing. Nothing caught it: the pages rendered, the tests passed, and the
    only symptom was two stray characters mid-paragraph.

    Checked with chr(92), because escaping is the thing being tested.
    """

    BACKSLASH = chr(92)

    @classmethod
    def setUpTestData(cls):
        call_command("seed_pages", verbosity=0)
        call_command("seed_services", verbosity=0)
        call_command("seed_catalogue", verbosity=0)
        call_command("seed_people", verbosity=0)

    def test_no_seeded_prose_contains_a_literal_backslash(self):
        from films.models import Movie
        from pages.models import Page
        from people.models import Person
        from services.models import ServiceOffering

        rows = (
            [(f"page {p.path}", p.body) for p in Page.objects.all()]
            + [(f"service {s.slug}", s.body) for s in ServiceOffering.objects.all()]
            + [(f"film {m.slug}", m.synopsis) for m in Movie.objects.all()]
            + [(f"person {p.slug}", p.bio) for p in Person.objects.all()]
        )

        for label, body in rows:
            with self.subTest(row=label):
                self.assertNotIn(self.BACKSLASH, body)
