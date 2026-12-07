"""The roster: /about/team's grid, and the profile route behind it.

BACKEND_PLAN deferred Person on the grounds that every field was inferred
from one nav line, "Directors, producers and crew", with no page component to
constrain it. There is a page component now, so the deferral expires — and
these tests pin the shapes that were actually chosen.
"""

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from films.models import Credit, Movie
from people.models import Person


class RosterTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)
        call_command("seed_people", verbosity=0)

    def roster(self, **params):
        return self.client.get(reverse("api:people:person-list"), params).json()

    def profile(self, slug="asha-rai"):
        return self.client.get(reverse("api:people:person-detail", args=[slug])).json()

    # --- the grid --------------------------------------------------------

    def test_the_roster_is_not_paginated(self):
        """/api/movies/ is the one enveloped endpoint in this project."""
        payload = self.roster()

        self.assertIsInstance(payload, list)
        self.assertNotIn("results", payload)

    def test_a_person_carries_everything_the_grid_tile_needs(self):
        person = next(p for p in self.roster() if p["slug"] == "asha-rai")

        self.assertEqual(person["name"], "Asha Rai")
        self.assertEqual(person["role"], "Director")
        self.assertEqual(person["department_label"], "Directing")
        self.assertEqual(person["path"], "/about/team/asha-rai")

    def test_an_unpublished_person_is_absent_from_the_roster(self):
        person = Person.objects.get(slug="asha-rai")
        person.is_published = False
        person.save(update_fields=["is_published"])

        self.assertNotIn("asha-rai", [p["slug"] for p in self.roster()])

    def test_the_department_filter_narrows_the_roster(self):
        slugs = [p["slug"] for p in self.roster(department="camera")]

        self.assertIn("ravi-shrestha", slugs)
        self.assertNotIn("asha-rai", slugs)

    # --- the profile rule ------------------------------------------------

    def test_a_bio_is_what_grants_a_profile_page(self):
        """THE RULE. Derived from the bio, never a checkbox — a flag would
        let someone publish a page with a photo, a job title and silence."""
        by_slug = {p["slug"]: p for p in self.roster()}

        self.assertTrue(by_slug["asha-rai"]["has_profile"])
        self.assertFalse(by_slug["sunil-maharjan"]["has_profile"])

    def test_clearing_the_bio_takes_the_profile_away(self):
        person = Person.objects.get(slug="asha-rai")
        person.bio = "   "
        person.save(update_fields=["bio"])

        self.assertFalse(Person.objects.get(slug="asha-rai").has_profile)

    # --- the profile page ------------------------------------------------

    def test_achievements_put_wins_first(self):
        """Wins, then nominations, then selections — whatever order they
        were entered in."""
        outcomes = [a["outcome"] for a in self.profile()["achievements"]]

        self.assertEqual(outcomes, ["won", "nominated", "selected"])

    def test_a_person_with_nothing_filled_in_emits_empty_sections(self):
        payload = self.profile("sunil-maharjan")

        self.assertEqual(payload["achievements"], [])
        self.assertEqual(payload["bio"], "")

    def test_an_unknown_slug_is_a_json_404(self):
        response = self.client.get(
            reverse("api:people:person-detail", args=["nobody"])
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response["Content-Type"], "application/json")

    # --- the filmography, which is the whole point of the FK -------------

    def test_the_filmography_is_derived_from_the_credit_rolls(self):
        """Not typed on the person. seed_people backfills Credit.person by
        matching the name that was already in the credit roll."""
        films = self.profile()["filmography"]

        self.assertEqual(len(films), 1)
        self.assertEqual(films[0]["title"], "The Hollow Season")
        self.assertEqual(films[0]["path"], "/movies/the-hollow-season")

    def test_two_jobs_on_one_film_are_one_row(self):
        """Asha both wrote and directed it. Listing the title twice would
        read as two films rather than one."""
        films = self.profile()["filmography"]

        self.assertEqual(films[0]["role"], "Director, Screenplay")

    def test_an_unpublished_film_never_reaches_a_filmography(self):
        """The roster must not leak a title the catalogue is hiding."""
        film = Movie.objects.get(slug="the-hollow-season")
        film.is_published = False
        film.save(update_fields=["is_published"])

        self.assertEqual(self.profile()["filmography"], [])

    def test_the_profile_query_count_does_not_grow_with_the_filmography(self):
        person = Person.objects.get(slug="asha-rai")
        film = Movie.objects.get(slug="the-hollow-season")
        Credit.objects.bulk_create(
            [
                Credit(movie=film, department="other", role=f"Role {n}", person=person, position=60 + n)
                for n in range(15)
            ]
        )

        url = reverse("api:people:person-detail", args=["asha-rai"])
        with self.assertNumQueries(4):
            self.client.get(url)


class CreditLinkTests(APITestCase):
    """What the person FK buys on the FILM side."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)
        call_command("seed_people", verbosity=0)

    def credits(self):
        url = reverse("api:films:movie-detail", args=["the-hollow-season"])
        return self.client.get(url).json()["credits"]

    def entry(self, role):
        for group in self.credits():
            for item in group["entries"]:
                if item["role"] == role:
                    return item
        raise AssertionError(f"no credit with role {role!r}")

    def test_a_credited_person_links_to_their_profile(self):
        self.assertEqual(self.entry("Director")["path"], "/about/team/asha-rai")

    def test_a_person_without_a_profile_is_named_but_not_linked(self):
        """Karma is on the roster with no bio. Linking him would land the
        reader on a page with a photo, a job title and nothing to read."""
        entry = self.entry("Dorje")

        self.assertEqual(entry["name"], "Karma Wangchuk")
        self.assertIsNone(entry["path"])

    def test_crew_with_no_roster_entry_is_still_credited(self):
        """Free-text names are why an editor can credit a grip without first
        creating a roster row for them."""
        entry = self.entry("Gaffer")

        self.assertEqual(entry["name"], "Sunil Maharjan")

    def test_renaming_on_the_roster_renames_every_credit(self):
        """THE DRIFT THE PLAN DEFERRED THIS MODEL TO AVOID. The credit prints
        the linked person's name, so one edit moves all of them."""
        person = Person.objects.get(slug="asha-rai")
        person.name = "Asha Rai-Gurung"
        person.save(update_fields=["name"])

        self.assertEqual(self.entry("Director")["name"], "Asha Rai-Gurung")

    def test_a_credit_needs_either_a_name_or_a_person(self):
        film = Movie.objects.get(slug="the-hollow-season")
        credit = Credit(movie=film, department="camera", role="Focus Puller")

        with self.assertRaises(ValidationError):
            credit.full_clean()
