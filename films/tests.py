"""M4: the catalogue, and the proof the three axes are independent."""

import json
from pathlib import Path

from django.contrib import admin
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from assets.models import Asset
from chrome.models import NavFeature, NavItem
from films.models import Credit, HomeRail, Movie, MovieVideo

CONTRACT = json.loads(
    (Path(__file__).resolve().parent.parent / "core" / "fixtures" / "chrome_contract.json")
    .read_text(encoding="utf-8")
)

LIST_URL = reverse("api:films:movie-list")
HOME_URL = reverse("api:films:home")


def detail_url(slug):
    return reverse("api:films:movie-detail", kwargs={"slug": slug})


def slugs(payload):
    return {row["slug"] for row in payload["results"]}


class AxisIndependenceTests(APITestCase):
    """The central modelling claim, made falsifiable.

    A single status enum cannot represent "shooting the next one while the
    last is in cinemas". These assertions fail immediately if the three axes
    are ever collapsed into one field.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)

    def test_a_film_can_be_in_production_and_now_showing_at_once(self):
        film = Movie.objects.get(slug="signal-from-the-ridge")

        self.assertEqual(film.production_stage, Movie.Stage.IN_PRODUCTION)
        self.assertTrue(film.is_now_showing)

    def test_that_film_appears_under_both_routes(self):
        """/movies/in-production AND /movies/now-showing, the same record."""
        in_production = self.client.get(LIST_URL, {"stage": "in_production"}).json()
        now_showing = self.client.get(LIST_URL, {"now_showing": "true"}).json()

        self.assertIn("signal-from-the-ridge", slugs(in_production))
        self.assertIn("signal-from-the-ridge", slugs(now_showing))

    def test_format_filter_returns_only_that_format(self):
        payload = self.client.get(LIST_URL, {"film_format": "documentary"}).json()

        self.assertTrue(payload["results"])
        for row in payload["results"]:
            self.assertEqual(row["format"], "documentary")

    def test_each_format_route_has_content(self):
        for fmt in ("feature", "short", "documentary", "series"):
            with self.subTest(format=fmt):
                payload = self.client.get(LIST_URL, {"film_format": fmt}).json()
                self.assertTrue(payload["results"], f"no films for ?format={fmt}")

    def test_filters_combine(self):
        payload = self.client.get(
            LIST_URL, {"film_format": "feature", "now_showing": "true"}
        ).json()

        for row in payload["results"]:
            self.assertEqual(row["format"], "feature")
            self.assertTrue(row["is_now_showing"])


class ArchiveAndOrderingTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)

    def test_archive_is_the_same_set_as_the_index_in_a_different_order(self):
        """/movies/archive is not a filter — it is the unfiltered queryset.

        navigation.js calls /movies "Everything we have made" and
        /movies/archive "Everything since 2014": the same set.
        """
        index = self.client.get(LIST_URL).json()
        archive = self.client.get(LIST_URL, {"ordering": "-release_year"}).json()

        self.assertEqual(slugs(index), slugs(archive))
        self.assertEqual(index["count"], archive["count"])

    def test_ordering_is_restricted_to_an_explicit_allowlist(self):
        """Left unset, the global OrderingFilter exposes every field.

        An unauthenticated caller could then sort by an unindexed text column.
        """
        response = self.client.get(LIST_URL, {"ordering": "synopsis"})
        payload = response.json()

        default = self.client.get(LIST_URL).json()
        # Rejected silently by DRF: the parameter is ignored, not honoured.
        self.assertEqual(
            [r["slug"] for r in payload["results"]],
            [r["slug"] for r in default["results"]],
        )

    def test_allowed_ordering_actually_sorts(self):
        payload = self.client.get(LIST_URL, {"ordering": "title"}).json()
        titles = [row["title"] for row in payload["results"]]

        self.assertEqual(titles, sorted(titles))


class CatalogueVisibilityTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)

    def test_unpublished_films_are_absent_from_the_list(self):
        film = Movie.objects.get(slug="paper-lanterns")
        film.is_published = False
        film.save()

        self.assertNotIn("paper-lanterns", slugs(self.client.get(LIST_URL).json()))

    def test_unpublished_films_are_absent_from_detail(self):
        film = Movie.objects.get(slug="paper-lanterns")
        film.is_published = False
        film.save()

        response = self.client.get(detail_url("paper-lanterns"))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_unknown_slug_is_a_json_404(self):
        response = self.client.get(detail_url("no-such-film"))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("application/json", response.headers["Content-Type"])
        self.assertIn("detail", response.json())

    def test_the_list_is_the_one_paginated_endpoint(self):
        """Every other endpoint in this project is deliberately unenveloped."""
        payload = self.client.get(LIST_URL).json()

        for key in ("count", "results"):
            self.assertIn(key, payload)

    def test_detail_carries_the_fuller_record(self):
        payload = self.client.get(detail_url("the-hollow-season")).json()

        for key in ("synopsis", "runtime_minutes", "stills"):
            self.assertIn(key, payload)

    def test_poster_src_is_the_shipped_placeholder_until_artwork_is_uploaded(self):
        payload = self.client.get(detail_url("the-hollow-season")).json()

        self.assertEqual(payload["poster"]["src"], "/placeholder-poster.svg")


class MetaLineTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)

    def test_meta_is_composed_from_the_fields_it_summarises(self):
        """An editor cannot type this, so it cannot drift."""
        payload = self.client.get(detail_url("the-hollow-season")).json()

        self.assertEqual(payload["meta"], "Feature · Winter 2027")

    def test_meta_falls_back_to_the_release_year(self):
        film = Movie.objects.get(slug="paper-lanterns")

        self.assertEqual(film.meta_line, "Short · 2024")

    def test_changing_the_format_changes_the_meta_line(self):
        film = Movie.objects.get(slug="the-hollow-season")
        film.format = Movie.Format.DOCUMENTARY
        film.save()

        self.assertEqual(film.meta_line, "Documentary · Winter 2027")


class FeaturedCardDerivationTests(APITestCase):
    """The mega-menu card is OFF by default — no menu ships one — but the
    capability is still shipped: an editor can add a card in the CMS and it
    derives its eyebrow, title, meta and href from a linked film.

    These tests build the card themselves rather than leaning on seed data.
    Code that still ships should stay covered even when nothing in the
    default content uses it.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("seed_pages", verbosity=0)
        call_command("seed_chrome", verbosity=0)
        call_command("seed_catalogue", verbosity=0)

    def setUp(self):
        self.film = Movie.objects.get(slug="the-hollow-season")
        self.feature = NavFeature.objects.create(
            item=NavItem.objects.get(slug="movies"), movie=self.film
        )

    def menu_item(self, item_id="movies"):
        payload = self.client.get(reverse("api:chrome:navigation")).json()
        return next(item for item in payload["menu"] if item["id"] == item_id)

    def test_no_menu_ships_a_card_by_default(self):
        """The default content has none. This is the assertion that fails if
        a card ever creeps back into the seed."""
        NavFeature.objects.all().delete()

        payload = self.client.get(reverse("api:chrome:navigation")).json()

        self.assertEqual([i for i in payload["menu"] if i["featured"]], [])
        for item in CONTRACT["navigation"]["menu"]:
            with self.subTest(item=item["id"]):
                self.assertIsNone(item["featured"])

    def test_a_card_added_in_the_cms_derives_from_the_film(self):
        card = self.menu_item()["featured"]

        self.assertEqual(card["title"], self.film.title)
        self.assertEqual(card["meta"], self.film.meta_line)
        self.assertEqual(card["href"], self.film.path)

    def test_changing_the_film_updates_the_menu(self):
        """The whole point of linking the card to a record."""
        self.film.production_stage = Movie.Stage.COMPLETED
        self.film.release_window = "Spring 2028"
        self.film.save()

        card = self.menu_item()["featured"]

        self.assertEqual(card["eyebrow"], "Completed")
        self.assertEqual(card["meta"], "Feature · Spring 2028")

    def test_an_override_still_wins_over_the_linked_film(self):
        """How a card could promote something that is not a film."""
        self.feature.title_override = "A hand-written title"
        self.feature.save()

        self.assertEqual(self.menu_item()["featured"]["title"], "A hand-written title")


class SeedIdempotencyTests(APITestCase):
    def test_seeding_the_catalogue_twice_changes_nothing(self):
        call_command("seed_catalogue", verbosity=0)
        before = Movie.objects.count()

        call_command("seed_catalogue", verbosity=0)

        self.assertEqual(Movie.objects.count(), before)

    def test_reseeding_chrome_restores_the_contract_including_no_cards(self):
        """`seed_chrome` loads the frozen contract, and the contract now says
        no menu has a featured card.

        WORTH KNOWING: that makes re-seeding destructive to a card an editor
        added in the CMS — `_seed_feature` deletes the row for any item whose
        contract entry is null. That is the command doing its job (it resets
        chrome to the contract), but it means `seed_chrome` is a setup command,
        not something to run against a live site.
        """
        call_command("seed_chrome", verbosity=0)
        call_command("seed_catalogue", verbosity=0)
        NavFeature.objects.create(
            item=NavItem.objects.get(slug="movies"),
            movie=Movie.objects.get(slug="the-hollow-season"),
        )

        call_command("seed_chrome", verbosity=0)

        self.assertEqual(NavFeature.objects.count(), 0)


class HomeHeroTests(APITestCase):
    """The hero reel: which films, in what order, with which image."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)

    def payload(self):
        return self.client.get(HOME_URL).json()

    def test_only_flagged_films_take_a_turn(self):
        hero = self.payload()["hero"]

        self.assertTrue(hero)
        flagged = set(
            Movie.objects.filter(is_hero=True).values_list("slug", flat=True)
        )
        self.assertEqual({slide["slug"] for slide in hero}, flagged)

    def test_the_reel_follows_hero_position_not_catalogue_position(self):
        """The two orders are independent — an editor can lead with the
        newest film without reshuffling the catalogue."""
        film = Movie.objects.get(slug="the-long-walk-home")
        film.hero_position = 0
        film.save()
        first = Movie.objects.get(slug="the-hollow-season")
        first.hero_position = 9
        first.save()

        hero = self.payload()["hero"]

        self.assertEqual(hero[0]["slug"], "the-long-walk-home")
        self.assertEqual(hero[-1]["slug"], "the-hollow-season")

    def test_an_unpublished_film_cannot_reach_the_hero(self):
        film = Movie.objects.get(slug="the-hollow-season")
        film.is_published = False
        film.save()

        slugs_in_hero = {slide["slug"] for slide in self.payload()["hero"]}

        self.assertTrue(film.is_hero)
        self.assertNotIn("the-hollow-season", slugs_in_hero)

    def test_a_slide_carries_the_wide_backdrop_not_the_card_art(self):
        """The hero is letterboxed; cropping 2:3 card art to it would throw
        away more than two-thirds of the frame."""
        slide = next(
            s for s in self.payload()["hero"] if s["slug"] == "the-hollow-season"
        )

        self.assertEqual(slide["backdrop"]["src"], "/backdrop-ridge.svg")
        self.assertEqual(slide["poster"]["src"], "/placeholder-poster.svg")
        self.assertNotEqual(slide["backdrop"]["src"], slide["poster"]["src"])

    def test_backdrop_falls_back_to_the_poster_when_none_is_uploaded(self):
        """A film promoted to the hero before anyone has made a wide still
        must still render, not render a hole."""
        film = Movie.objects.get(slug="the-hollow-season")
        film.backdrop = None
        film.save()

        slide = next(
            s for s in self.payload()["hero"] if s["slug"] == "the-hollow-season"
        )

        self.assertEqual(slide["backdrop"]["src"], slide["poster"]["src"])

    def test_backdrop_is_null_when_the_film_has_no_image_at_all(self):
        film = Movie.objects.get(slug="the-hollow-season")
        film.backdrop = None
        film.poster = None
        film.save()

        slide = next(
            s for s in self.payload()["hero"] if s["slug"] == "the-hollow-season"
        )

        self.assertIsNone(slide["backdrop"])

    def test_a_slide_carries_the_copy_the_carousel_renders(self):
        slide = self.payload()["hero"][0]

        for key in ("title", "path", "meta", "logline", "synopsis", "is_now_showing"):
            self.assertIn(key, slide)


class HomeRailTests(APITestCase):
    """Each rail resolves its source to the same set as the route it links to."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)

    def rails(self):
        return {rail["id"]: rail for rail in self.client.get(HOME_URL).json()["rails"]}

    def test_rails_arrive_in_editor_order(self):
        ordered = list(
            HomeRail.objects.live().values_list("key", flat=True)
        )
        payload = self.client.get(HOME_URL).json()["rails"]

        self.assertEqual([rail["id"] for rail in payload], ordered)

    def test_every_rail_matches_its_source_predicate(self):
        rails = self.rails()

        for slug, check in (
            ("now-showing", lambda f: f["is_now_showing"]),
            ("in-production", lambda f: f["production_stage"] == "in_production"),
            ("features", lambda f: f["format"] == "feature"),
            ("documentaries", lambda f: f["format"] == "documentary"),
            ("shorts", lambda f: f["format"] == "short"),
            ("series", lambda f: f["format"] == "series"),
        ):
            with self.subTest(rail=slug):
                films = rails[slug]["films"]
                self.assertTrue(films, f"{slug} rail is empty")
                for film in films:
                    self.assertTrue(check(film), f"{film['slug']} does not belong")

    def test_a_rail_links_to_the_route_that_shows_the_same_set(self):
        """`see all` must not lead somewhere narrower than the rail."""
        rails = self.rails()
        rail = rails["documentaries"]

        listed = self.client.get(LIST_URL, {"film_format": "documentary"}).json()

        self.assertEqual(rail["href"], "/movies/documentaries")
        self.assertEqual(
            {f["slug"] for f in rail["films"]}, slugs(listed)
        )

    def test_the_limit_truncates_the_row(self):
        rail = HomeRail.objects.get(key="features")
        rail.limit = 1
        rail.save()

        self.assertEqual(len(self.rails()["features"]["films"]), 1)

    def test_the_latest_source_orders_by_release_year(self):
        HomeRail.objects.create(
            key="latest", title="Latest", source=HomeRail.Source.LATEST, position=99
        )

        films = self.rails()["latest"]["films"]
        years = [f["release_year"] for f in films if f["release_year"]]

        self.assertEqual(years, sorted(years, reverse=True))

    def test_an_unpublished_rail_disappears_from_the_homepage(self):
        rail = HomeRail.objects.get(key="shorts")
        rail.is_published = False
        rail.save()

        self.assertNotIn("shorts", self.rails())

    def test_an_unpublished_film_is_absent_from_every_rail(self):
        film = Movie.objects.get(slug="the-salt-road")
        film.is_published = False
        film.save()

        for rail in self.rails().values():
            with self.subTest(rail=rail["id"]):
                self.assertNotIn("the-salt-road", {f["slug"] for f in rail["films"]})


class HomeShapeTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)

    def test_the_homepage_is_one_request(self):
        payload = self.client.get(HOME_URL).json()

        self.assertEqual(set(payload), {"hero", "rails"})

    def test_it_is_not_paginated(self):
        """Unlike /api/movies/ — the landing page is a fixed, small payload."""
        payload = self.client.get(HOME_URL).json()

        self.assertNotIn("results", payload)

    def test_the_query_count_does_not_grow_with_the_catalogue(self):
        """The footer shipped an N+1 that a ceiling test missed because its
        fixtures were too thin. This one compares two real catalogue sizes, so
        a per-film query shows up as a difference rather than a number nobody
        checks."""
        self.client.get(HOME_URL)  # warm the connection, so both counts are steady-state

        with CaptureQueriesContext(connection) as small:
            self.client.get(HOME_URL)

        poster = Asset.objects.first()
        Movie.objects.bulk_create(
            Movie(
                slug=f"extra-{n}",
                title=f"Extra {n}",
                format=Movie.Format.FEATURE,
                production_stage=Movie.Stage.COMPLETED,
                is_now_showing=True,
                release_year=2020 + n,
                poster=poster,
                position=50 + n,
            )
            for n in range(12)
        )

        with CaptureQueriesContext(connection) as large:
            self.client.get(HOME_URL)

        self.assertGreater(Movie.objects.count(), 12)
        self.assertEqual(len(large), len(small))


class EditorReachabilityTests(TestCase):
    """The homepage is only editor-controlled if the fields are in the admin.

    Every gate in `check.py` is blind to this: system checks do not read
    fieldsets, the API suite goes through serializers, and the schema gate
    reads neither. A `ModelAdmin` with explicit `fieldsets` silently drops a
    new field, and an unregistered model is simply invisible — both pass
    everything else while the README's promise quietly stops being true.
    """

    @classmethod
    def setUpTestData(cls):
        cls.request = RequestFactory().get("/admin/")
        cls.request.user = User(is_superuser=True, is_staff=True)

    def admin_fields(self, model):
        model_admin = admin.site._registry[model]
        return {
            name
            for _, options in model_admin.get_fieldsets(self.request)
            for name in options["fields"]
        }

    def test_a_film_can_be_promoted_to_the_hero_from_the_admin(self):
        fields = self.admin_fields(Movie)

        self.assertIn("is_hero", fields)
        self.assertIn("hero_position", fields)

    def test_the_wide_backdrop_is_uploadable_from_the_admin(self):
        self.assertIn("backdrop", self.admin_fields(Movie))

    def test_rails_are_editable_without_a_deploy(self):
        self.assertIn(HomeRail, admin.site._registry)

        fields = self.admin_fields(HomeRail)
        for name in ("title", "key", "source", "limit", "href", "position"):
            with self.subTest(field=name):
                self.assertIn(name, fields)

    def test_the_changelist_previews_what_a_rail_will_show(self):
        """An editor picking a source should not have to guess whether it
        resolves to anything."""
        call_command("seed_catalogue", verbosity=0)
        model_admin = admin.site._registry[HomeRail]

        rail = HomeRail.objects.get(key="now-showing")

        self.assertIn("film_count", model_admin.list_display)
        self.assertEqual(model_admin.film_count(rail), len(rail.queryset()))
        self.assertGreater(model_admin.film_count(rail), 0)


class MovieDetailPayloadTests(APITestCase):
    """The film page: specs, credits, accolades and a trailer.

    BACKEND_PLAN deferred all four ("Movie detail extras: cast, crew, runtime
    display, trailers, festival selections") on the grounds that nothing in
    the frontend evidenced them. They are evidenced now. What the deferral was
    protecting against was guessing a schema, so these tests pin the shapes
    that were actually chosen rather than the ones that were convenient.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)

    def detail(self, slug="the-hollow-season"):
        url = reverse("api:films:movie-detail", args=[slug])
        return self.client.get(url).json()

    # --- the blank rule --------------------------------------------------

    def test_a_film_with_nothing_filled_in_emits_empty_sections(self):
        """THE RULE THE BRIEF ASKED FOR, enforced at the API rather than in
        JSX. An empty list cannot render a stray heading; a guard in the
        component can be forgotten the next time someone edits it."""
        payload = self.detail("nine-bends")

        self.assertEqual(payload["technical"], [])
        self.assertEqual(payload["credits"], [])
        self.assertEqual(payload["accolades"], [])
        self.assertEqual(payload["stills"], [])
        self.assertEqual(payload["trailers"], [])

    def test_a_blank_spec_is_dropped_rather_than_sent_empty(self):
        film = Movie.objects.get(slug="the-hollow-season")
        film.colour = ""
        film.save(update_fields=["colour"])

        labels = [row["label"] for row in self.detail()["technical"]]

        self.assertNotIn("Colour", labels)
        self.assertIn("Sound", labels, "dropping one spec dropped the others")

    def test_runtime_is_a_spec_row_and_carries_its_unit(self):
        """It is rendered in the same vertical list as the rest, so the page
        never has to know that this one came from an integer column."""
        rows = {r["label"]: r["value"] for r in self.detail()["technical"]}

        self.assertEqual(rows["Runtime"], "108 min")

    # --- credits ---------------------------------------------------------

    def test_credits_are_grouped_and_ordered_like_a_credit_roll(self):
        """Department order comes from the enum's declaration order, not from
        the alphabet - 'camera' sorts before 'directing' and that would read
        as nonsense."""
        departments = [group["department"] for group in self.detail()["credits"]]

        self.assertEqual(
            departments,
            ["cast", "directing", "writing", "producing", "camera", "editorial", "sound", "music"],
        )

    def test_an_empty_department_is_absent_not_present_and_empty(self):
        groups = {g["department"] for g in self.detail()["credits"]}

        self.assertNotIn("other", groups)

    def test_entries_keep_the_editors_order_within_a_department(self):
        writing = next(g for g in self.detail()["credits"] if g["department"] == "writing")

        self.assertEqual(
            [e["role"] for e in writing["entries"]], ["Screenplay", "Story"]
        )

    # --- accolades -------------------------------------------------------

    def test_wins_come_before_nominations_and_selections(self):
        outcomes = [a["outcome"] for a in self.detail()["accolades"]]

        self.assertEqual(outcomes, ["won", "nominated", "selected"])

    def test_outcome_carries_a_human_label(self):
        """The page prints this; composing it in JSX would put the wording in
        two places and let them drift."""
        first = self.detail()["accolades"][0]

        self.assertEqual(first["outcome_label"], "Won")

    # --- videos ----------------------------------------------------------

    def test_the_embed_url_is_rebuilt_not_echoed(self):
        """THE SECURITY CLAIM. The page drops this into an iframe src, so the
        value must be one this project constructed from a parsed id - never
        the string an editor pasted."""
        video = self.detail()["trailers"][0]

        self.assertEqual(video["provider"], "youtube")
        self.assertEqual(
            video["embed_url"], "https://www.youtube-nocookie.com/embed/aqz-KE-bpKQ"
        )

    def test_the_raw_url_is_never_serialised(self):
        """So no future component can reach for the unsafe one by mistake."""
        self.assertNotIn("url", self.detail()["trailers"][0])

    def test_an_untitled_video_still_gets_a_heading(self):
        film = Movie.objects.get(slug="the-hollow-season")
        film.videos.filter(kind="trailer").update(title="")

        self.assertEqual(self.detail()["trailers"][0]["title"], "Trailer")

    # --- cost ------------------------------------------------------------

    # --- the clips / trailer split ---------------------------------------

    def test_clips_are_uploaded_images_not_embeds(self):
        """The Clips rail is `stills` — an Asset per row, uploaded in the CMS.
        It was briefly built on MovieVideo; this is what stops it drifting
        back, since both would render in the same place."""
        clips = self.detail()["stills"]

        self.assertEqual(len(clips), 3)
        for clip in clips:
            with self.subTest(caption=clip["caption"]):
                self.assertIn("src", clip["image"])
                self.assertNotIn("embed_url", clip)

    def test_a_video_can_only_ever_be_a_trailer_or_a_teaser(self):
        """The `clip` and `behind_the_scenes` kinds were removed when clips
        became images. Two different things called a clip is a question every
        editor would otherwise have had to ask once."""
        declared = {kind for kind, _ in MovieVideo.Kind.choices}

        self.assertEqual(declared, {"trailer", "teaser"})

    def test_a_retired_kind_no_longer_validates(self):
        film = Movie.objects.get(slug="the-hollow-season")
        video = MovieVideo(
            movie=film, kind="clip", url="https://www.youtube.com/watch?v=aqz-KE-bpKQ"
        )

        with self.assertRaises(ValidationError):
            video.full_clean()

    def test_the_detail_query_count_does_not_grow_with_the_credit_roll(self):
        """Grouping happens in Python over a prefetch. Without it this is an
        N+1 that only shows up on the films that are finished enough to have
        a full crew - which is to say, the ones people look at."""
        film = Movie.objects.get(slug="the-hollow-season")
        before = self.detail()

        Credit.objects.bulk_create(
            [
                Credit(movie=film, department="camera", role=f"Grip {n}", name=f"Crew {n}", position=50 + n)
                for n in range(20)
            ]
        )

        url = reverse("api:films:movie-detail", args=["the-hollow-season"])
        # Six, one per table and not one more: movie, stills, the assets those
        # stills point at, credits, accolades, videos. It was five until the
        # Clips rail had rows — with no stills, Django skips the second level
        # of `stills__asset` entirely. The number that matters is that it does
        # not move when the CONTENT grows, which is what this test adds.
        with self.assertNumQueries(6):
            self.client.get(url)

        self.assertGreater(
            len(self.detail()["credits"]), 0, "sanity: the credits still render"
        )
        self.assertEqual(len(before["credits"]), 8)


class MovieVideoValidationTests(TestCase):
    """What may be framed, and what may not."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)
        cls.film = Movie.objects.get(slug="nine-bends")

    def test_a_non_embeddable_host_is_rejected(self):
        """An editor pasting any URL would otherwise make the CMS an
        embedding vector for an arbitrary origin."""
        video = MovieVideo(movie=self.film, url="https://example.com/trailer.mp4")

        with self.assertRaises(ValidationError) as caught:
            video.full_clean()

        self.assertIn("url", caught.exception.error_dict)

    def test_rejection_happens_on_save_not_only_in_the_admin_form(self):
        """The seed commands and the shell write here too."""
        with self.assertRaises(ValidationError):
            MovieVideo.objects.create(
                movie=self.film, url="https://malicious.example/embed/x"
            )

    def test_the_youtube_share_link_shape_is_understood(self):
        video = MovieVideo(movie=self.film, url="https://youtu.be/aqz-KE-bpKQ")

        self.assertEqual(video.parsed, ("youtube", "aqz-KE-bpKQ"))

    def test_a_vimeo_link_normalises_to_the_player_host(self):
        video = MovieVideo(movie=self.film, url="https://vimeo.com/76979871")

        self.assertEqual(
            video.embed_url, "https://player.vimeo.com/video/76979871"
        )

    def test_a_youtube_url_with_no_video_id_is_rejected(self):
        """A channel page is a YouTube URL and is not a video."""
        video = MovieVideo(movie=self.film, url="https://www.youtube.com/@cryptidfilms")

        with self.assertRaises(ValidationError):
            video.full_clean()
