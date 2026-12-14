"""M6: the public write surface.

Every client here is `APIClient(enforce_csrf_checks=True)`. The default client
bypasses CSRF, so a suite built on it would pass while the real protection was
absent — which is exactly the failure this milestone exists to prevent.
"""

from datetime import timedelta

from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from contact.models import ContactDesk, Submission
from core.signing import issue_submission_token

DESKS_URL = reverse("api:contact:desks")
ENQUIRY_URL = reverse("api:contact:enquiry")
PRESS_URL = reverse("api:contact:press")
NAV_URL = reverse("api:chrome:navigation")

VALID = {
    "name": "Asha Rai",
    "email": "asha@example.com",
    "organisation": "Rai Pictures",
    "message": "We are looking for a production partner for a feature.",
    "consent": True,
}

LOCMEM = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "contact-tests",
    }
}


class ContactTestCase(APITestCase):
    """Shared setup: real CSRF enforcement and a working token."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_contact", verbosity=0)
        call_command("seed_chrome", verbosity=0)

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)

    def tokens(self, seconds_on_form=10):
        """A CSRF cookie, and a token stamped as if a human filled the form.

        A test completes in milliseconds; a person does not. The submission
        token carries its issue time and the serializer treats a sub-two-second
        completion as a bot, so a token minted and used in the same instant is
        correctly flagged as spam — which is the behaviour under test in
        SpamHandlingTests, and noise everywhere else.

        The endpoint's own token is exercised by DeskEndpointTests and by
        test_a_token_used_instantly_is_treated_as_a_bot below.
        """
        csrf = self.client.get(NAV_URL).cookies["csrftoken"].value
        issued = timezone.now() - timedelta(seconds=seconds_on_form)
        return csrf, issue_submission_token(issued)

    def post_enquiry(self, url=ENQUIRY_URL, **overrides):
        csrf, token = self.tokens()
        body = {**VALID, "submission_token": token, **overrides}
        return self.client.post(
            url, body, format="json", headers={"x-csrftoken": csrf}
        )


class DeskEndpointTests(ContactTestCase):
    def test_the_desks_are_listed(self):
        payload = self.client.get(DESKS_URL).json()

        self.assertEqual(len(payload["desks"]), 3)
        self.assertEqual(
            {d["id"] for d in payload["desks"]},
            {"enquiry", "press", "visit"},
        )

    def test_the_script_submissions_desk_is_gone(self):
        """Removed at the client's request. It must not come back through a
        re-seed, which is what `prune` in seed_contact guards."""
        payload = self.client.get(DESKS_URL).json()

        self.assertNotIn("submissions", {d["id"] for d in payload["desks"]})

    def test_only_two_desks_accept_submissions(self):
        payload = self.client.get(DESKS_URL).json()
        forms = {d["id"] for d in payload["desks"] if d["is_form"]}

        self.assertEqual(forms, {"enquiry", "press"})

    def test_the_desks_endpoint_mints_a_token(self):
        payload = self.client.get(DESKS_URL).json()

        self.assertTrue(payload["submission_token"])

    def test_the_desks_endpoint_is_never_cached(self):
        """It mints a single-use-ish token; a cached one would be stale."""
        response = self.client.get(DESKS_URL)

        self.assertEqual(response["Cache-Control"], "no-store")


class CsrfEnforcementTests(ContactTestCase):
    def test_anonymous_post_without_a_csrf_token_is_rejected(self):
        """The test that returns 201 if CsrfProtected is ever removed.

        APIView.as_view() is csrf_exempt, and SessionAuthentication returns
        None for an anonymous request before it ever reaches enforce_csrf —
        so without the explicit permission class there is NO csrf check here.
        """
        token = self.client.get(DESKS_URL).json()["submission_token"]

        response = self.client.post(
            ENQUIRY_URL, {**VALID, "submission_token": token}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("application/json", response.headers["Content-Type"])
        self.assertIn("detail", response.json())
        self.assertEqual(Submission.objects.count(), 0)

    def test_a_valid_submission_is_accepted(self):
        response = self.post_enquiry()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 1)
        self.assertEqual(Submission.objects.first().status, Submission.Status.NEW)


class ValidationTests(ContactTestCase):
    def test_missing_consent_is_a_json_400(self):
        response = self.post_enquiry(consent=False)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("application/json", response.headers["Content-Type"])
        self.assertIn("detail", response.json())
        self.assertEqual(Submission.objects.count(), 0)

    def test_a_missing_submission_token_is_rejected(self):
        csrf = self.client.get(NAV_URL).cookies["csrftoken"].value

        response = self.client.post(
            ENQUIRY_URL, VALID, format="json", headers={"x-csrftoken": csrf}
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_a_tampered_submission_token_is_rejected(self):
        response = self.post_enquiry(submission_token="not-a-real-token")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_press_rejects_an_unknown_film_slug(self):
        csrf, token = self.tokens()

        response = self.client.post(
            PRESS_URL,
            {**VALID, "submission_token": token, "outlet": "Kantipur",
             "request_type": "screener", "movie_slug": "no-such-film"},
            format="json",
            headers={"x-csrftoken": csrf},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_press_resolves_a_known_film_slug(self):
        call_command("seed_catalogue", verbosity=0)
        csrf, token = self.tokens()

        response = self.client.post(
            PRESS_URL,
            {**VALID, "submission_token": token, "outlet": "Kantipur",
             "request_type": "screener", "movie_slug": "the-hollow-season"},
            format="json",
            headers={"x-csrftoken": csrf},
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.first().movie.slug, "the-hollow-season")


class SpamHandlingTests(ContactTestCase):
    def test_a_token_used_instantly_is_treated_as_a_bot(self):
        """The timing half of the spam check, against the REAL endpoint token.

        No human reads four fields and types a message in under two seconds.
        Like the honeypot, this is accepted with 201 rather than rejected.
        """
        csrf = self.client.get(NAV_URL).cookies["csrftoken"].value
        token = self.client.get(DESKS_URL).json()["submission_token"]

        response = self.client.post(
            ENQUIRY_URL,
            {**VALID, "submission_token": token},
            format="json",
            headers={"x-csrftoken": csrf},
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.first().status, Submission.Status.SPAM)

    def test_a_filled_honeypot_is_accepted_and_flagged(self):
        """201, not 400.

        A 400 tells a bot exactly which field to leave blank next time. A
        silent 201 tells it nothing and costs one row an editor filters out.
        """
        response = self.post_enquiry(website="http://spam.example")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 1)
        self.assertEqual(Submission.objects.first().status, Submission.Status.SPAM)

    def test_a_flagged_submission_sends_no_mail(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.post_enquiry(website="http://spam.example")

        self.assertEqual(len(mail.outbox), 0)

    def test_the_spam_response_is_indistinguishable_from_a_real_one(self):
        clean = self.post_enquiry()
        Submission.objects.all().delete()
        cache.clear()
        spam = self.post_enquiry(website="x")

        self.assertEqual(clean.status_code, spam.status_code)
        self.assertEqual(clean.json(), spam.json())

    def test_a_raw_ip_is_never_stored(self):
        self.post_enquiry()
        submission = Submission.objects.first()

        self.assertTrue(submission.remote_ip_hash)
        self.assertNotIn("127.0.0.1", submission.remote_ip_hash)
        self.assertEqual(len(submission.remote_ip_hash), 64)


class NotificationTests(ContactTestCase):
    def test_a_clean_submission_sends_one_email(self):
        """captureOnCommitCallbacks is required.

        TestCase wraps each test in a transaction that is rolled back, so
        on_commit callbacks never fire without this — the assertion would see
        an empty outbox and the test would be meaningless.
        """
        with self.captureOnCommitCallbacks(execute=True):
            response = self.post_enquiry()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Asha Rai", mail.outbox[0].subject)

    def test_the_email_goes_to_the_desk_routing_address(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.post_enquiry()

        desk = ContactDesk.objects.get(key="enquiry")
        self.assertEqual(mail.outbox[0].to, [desk.routing_email])

    def test_a_failing_notification_does_not_fail_the_request(self):
        """robust=True: the row is saved, so a 500 here is the worst outcome."""
        ContactDesk.objects.filter(key="enquiry").update(routing_email="")

        with self.captureOnCommitCallbacks(execute=True):
            response = self.post_enquiry()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 0)


@override_settings(CACHES=LOCMEM, REST_FRAMEWORK={
    **settings.REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {**settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
                               "contact": "5/hour"},
})
class ThrottleTests(ContactTestCase):
    def test_the_sixth_submission_in_an_hour_is_rejected(self):
        statuses = [self.post_enquiry().status_code for _ in range(6)]

        self.assertEqual(statuses.count(status.HTTP_201_CREATED), 5)
        self.assertEqual(statuses[-1], status.HTTP_429_TOO_MANY_REQUESTS)

    def test_a_forged_forwarded_header_does_not_reset_the_bucket(self):
        csrf, _ = self.tokens()
        statuses = []
        for i in range(7):
            token = self.client.get(DESKS_URL).json()["submission_token"]
            response = self.client.post(
                ENQUIRY_URL,
                {**VALID, "submission_token": token},
                format="json",
                headers={"x-csrftoken": csrf, "x-forwarded-for": f"198.51.100.{i}"},
            )
            statuses.append(response.status_code)

        self.assertIn(status.HTTP_429_TOO_MANY_REQUESTS, statuses)

    def test_the_429_body_is_json(self):
        for _ in range(6):
            response = self.post_enquiry()

        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("application/json", response.headers["Content-Type"])


class CacheBackendTests(APITestCase):
    def test_the_throttle_cache_is_shared_across_processes(self):
        """Replaces a test that would have passed under the wrong default.

        Two LocMemCache handles share a module-level `_caches` dict, so a
        "these are separate clients" assertion passes even when the backend is
        the per-process default it was meant to detect. Asserting the backend
        itself is the only version of this check that can fail.
        """
        self.assertEqual(
            settings.CACHES["default"]["BACKEND"],
            "django.core.cache.backends.filebased.FileBasedCache",
        )


class TokenAndEtagInteractionTests(ContactTestCase):
    def test_a_revalidated_304_does_not_invalidate_the_form(self):
        """The defect that put the token on /api/navigation/ in the draft.

        That endpoint carries an ETag, and a 304 returns no body — so a client
        replaying its cached payload would hold a stale token and every
        revalidated page load would 400 the form. Minting on the desks
        endpoint, which is no-store, is what makes this sequence work.
        """
        self.assertEqual(self.post_enquiry().status_code, status.HTTP_201_CREATED)

        first = self.client.get(NAV_URL)
        revalidated = self.client.get(
            NAV_URL, headers={"if-none-match": first["ETag"]}
        )
        self.assertEqual(revalidated.status_code, status.HTTP_304_NOT_MODIFIED)

        self.assertEqual(self.post_enquiry().status_code, status.HTTP_201_CREATED)
        self.assertEqual(Submission.objects.count(), 2)


class SeedIdempotencyTests(APITestCase):
    def test_seeding_desks_twice_changes_nothing(self):
        call_command("seed_contact", verbosity=0)
        before = ContactDesk.objects.count()

        call_command("seed_contact", verbosity=0)

        self.assertEqual(ContactDesk.objects.count(), before)
