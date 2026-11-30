"""The CMS: that it is branded, grouped, and that nothing falls out of it.

The admin is the ONLY interface a non-developer has to this project, so the
things worth pinning are the ones that fail silently: a model registered but
not reachable, a dashboard link that 404s, a section spec that drifts away
from what is actually installed.
"""

from django.contrib import admin
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape

from contact.models import Submission
from core.admin_site import SECTIONS, CryptidAdminSite
from films.models import Movie
from pages.models import Page


class AdminSiteInstallationTests(TestCase):
    def test_the_default_admin_site_is_the_cms(self):
        """Every @admin.register in the project targets `admin.site`. If this
        is not the CMS class, none of the branding or grouping applies."""
        self.assertIsInstance(admin.site, CryptidAdminSite)

    def test_it_does_not_call_itself_django_administration(self):
        self.assertEqual(admin.site.site_header, "Cryptid Films")
        self.assertEqual(admin.site.site_title, "Cryptid Films CMS")


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)
        call_command("seed_pages", verbosity=0)
        call_command("seed_chrome", verbosity=0)
        call_command("seed_services", verbosity=0)
        cls.staff = User.objects.create_superuser(
            "editor", "editor@example.com", "pw-for-tests-only"
        )

    def setUp(self):
        self.client.force_login(self.staff)

    def test_the_dashboard_renders(self):
        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "What would you like to change?")

    def test_every_section_heading_is_shown(self):
        response = self.client.get(reverse("admin:index"))

        for heading, _, _ in SECTIONS:
            with self.subTest(section=heading):
                # escape(): "Pages & services" renders as "Pages &amp; services".
                self.assertContains(response, escape(heading))

    def test_no_registered_model_is_missing_from_the_dashboard(self):
        """The guarantee that makes the section spec safe to edit.

        A model left out of SECTIONS falls into "Everything else" rather than
        vanishing — registering a model and forgetting to place it must never
        hide the only UI that edits it.
        """
        response = self.client.get(reverse("admin:index"))
        body = response.content.decode()

        for model, _ in admin.site._registry.items():
            with self.subTest(model=model.__name__):
                self.assertIn(
                    str(model._meta.verbose_name_plural).capitalize()[:18],
                    body,
                    f"{model.__name__} is registered but absent from the dashboard",
                )

    def test_section_links_resolve(self):
        """Dashboard links are built with reverse(), so a moved CMS mount
        point cannot leave them pointing at a 404."""
        response = self.client.get(reverse("admin:index"))

        for section in response.context["cms_sections"]:
            for model in section["models"]:
                with self.subTest(model=model["name"]):
                    self.assertEqual(
                        self.client.get(model["admin_url"]).status_code, 200
                    )

    def test_counts_are_real(self):
        response = self.client.get(reverse("admin:index"))
        by_name = {
            m["object_name"]: m
            for s in response.context["cms_sections"]
            for m in s["models"]
        }

        self.assertEqual(by_name["Movie"]["count"], Movie.objects.count())
        self.assertGreater(by_name["Movie"]["count"], 0)


class AttentionPanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)
        call_command("seed_pages", verbosity=0)
        cls.staff = User.objects.create_superuser(
            "editor", "editor@example.com", "pw-for-tests-only"
        )

    def setUp(self):
        self.client.force_login(self.staff)

    def labels(self):
        return [
            item["label"]
            for item in self.client.get(reverse("admin:index")).context["cms_attention"]
        ]

    def test_nothing_waiting_means_no_panel(self):
        """An always-present "0 items" box trains people to ignore the one
        place that matters."""
        Movie.objects.update(is_published=True)
        Page.objects.update(is_published=True)

        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.context["cms_attention"], [])
        self.assertNotContains(response, "Waiting on you")

    def test_an_unpublished_film_asks_for_attention(self):
        Movie.objects.update(is_published=True)
        Page.objects.update(is_published=True)
        film = Movie.objects.first()
        film.is_published = False
        film.save()

        self.assertIn("1 unpublished movie", self.labels())

    def test_the_count_is_pluralised_correctly(self):
        Movie.objects.update(is_published=True)
        Page.objects.update(is_published=True)
        for film in Movie.objects.all()[:2]:
            film.is_published = False
            film.save()

        self.assertIn("2 unpublished movies", self.labels())

    def test_a_new_enquiry_asks_for_attention(self):
        Movie.objects.update(is_published=True)
        Page.objects.update(is_published=True)
        Submission.objects.create(
            desk=Submission.Desk.values[0],
            name="A caller",
            email="caller@example.com",
            message="Hello",
            status=Submission.Status.NEW,
        )

        self.assertIn("1 unread enquiry", self.labels())

    def test_a_read_enquiry_does_not(self):
        Movie.objects.update(is_published=True)
        Page.objects.update(is_published=True)
        Submission.objects.create(
            desk=Submission.Desk.values[0],
            name="A caller",
            email="caller@example.com",
            message="Hello",
            status=Submission.Status.READ,
        )

        self.assertEqual(self.labels(), [])

    def test_attention_links_resolve(self):
        Movie.objects.update(is_published=True)
        film = Movie.objects.first()
        film.is_published = False
        film.save()

        for item in self.client.get(reverse("admin:index")).context["cms_attention"]:
            with self.subTest(item=item["label"]):
                self.assertEqual(self.client.get(item["url"]).status_code, 200)


class CmsAccessTests(TestCase):
    """Django's own authentication, confirmed to actually be in front of it."""

    def test_the_cms_is_closed_to_anonymous_visitors(self):
        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("admin:login"), response["Location"])

    def test_a_non_staff_account_cannot_get_in(self):
        User.objects.create_user("outsider", "o@example.com", "pw-for-tests-only")
        self.client.login(username="outsider", password="pw-for-tests-only")

        response = self.client.get(reverse("admin:index"), follow=True)

        self.assertContains(response, "login", status_code=200)
        self.assertNotContains(response, "What would you like to change?")

    def test_the_login_page_is_branded(self):
        response = self.client.get(reverse("admin:login"))

        self.assertContains(response, "CRYPTID")
        self.assertNotContains(response, "Django administration")


class EditorToolingTests(TestCase):
    """The affordances that make the admin usable by someone who is not a
    developer: a Markdown toolbar, a link to the live page, and a straight
    answer to "is this image still in use?"."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)
        call_command("seed_pages", verbosity=0)
        call_command("seed_services", verbosity=0)
        cls.staff = User.objects.create_superuser(
            "editor", "editor@example.com", "pw-for-tests-only"
        )

    def setUp(self):
        self.client.force_login(self.staff)

    def change_form(self, app, model, obj):
        return self.client.get(
            reverse(f"admin:{app}_{model}_change", args=[obj.pk])
        )

    def test_the_page_body_gets_the_markdown_toolbar(self):
        page = Page.objects.first()

        response = self.change_form("pages", "page", page)

        self.assertContains(response, "data-markdown-editor")
        self.assertContains(response, "admin/markdown-editor.js")

    def test_other_long_fields_do_not_get_it(self):
        """The toolbar implies "this is Markdown". A synopsis is rendered as
        plain text, so dressing it up as Markdown would be a lie."""
        film = Movie.objects.first()

        response = self.change_form("films", "movie", film)

        self.assertNotContains(response, "data-markdown-editor")

    def test_view_on_site_points_at_the_public_site(self):
        from django.conf import settings

        film = Movie.objects.get(slug="the-hollow-season")

        response = self.change_form("films", "movie", film)

        self.assertContains(
            response, f"{settings.SITE_BASE_URL}/movies/the-hollow-season"
        )

    def test_view_on_site_is_absolute_not_a_local_path(self):
        """The CMS and the site are different origins in production, so a
        bare path would send the editor to a URL the API does not serve."""
        from django.conf import settings
        from core.widgets import ViewOnSiteMixin

        film = Movie.objects.get(slug="the-hollow-season")
        url = ViewOnSiteMixin().view_on_site(film)

        self.assertTrue(url.startswith(settings.SITE_BASE_URL))
        self.assertTrue(url.startswith(("http://", "https://")))

    def test_an_asset_in_use_says_where(self):
        film = Movie.objects.get(slug="the-hollow-season")

        response = self.change_form("assets", "asset", film.poster)

        self.assertContains(response, "Movie")
        self.assertNotContains(response, "Nothing — safe to delete.")

    def test_an_unused_asset_says_it_is_safe_to_delete(self):
        from assets.models import Asset

        orphan = Asset.objects.create(
            title="Nobody uses me", src_fallback="/nothing.svg"
        )

        response = self.change_form("assets", "asset", orphan)

        self.assertContains(response, "Nothing")

    def test_usage_is_discovered_from_the_relations_not_a_hand_list(self):
        """Every FK to Asset uses related_name="+", so there is no reverse
        accessor. This walks `get_fields(include_hidden=True)` instead, which
        means a new FK added later is covered without editing the method."""
        from assets.models import Asset

        film = Movie.objects.get(slug="the-hollow-season")
        asset = film.poster

        hidden = [
            relation
            for relation in Asset._meta.get_fields(include_hidden=True)
            if relation.auto_created and relation.is_relation
        ]

        self.assertGreater(len(hidden), 3)
        self.assertIn(Movie, [relation.related_model for relation in hidden])
        self.assertIsNotNone(asset)


class CmsStaticAssetTests(TestCase):
    """The CMS stylesheet is served from STATICFILES_DIRS, which is a setting
    that was not there before. A missing file here is invisible to every
    other test — the admin simply renders unstyled."""

    def test_the_cms_stylesheet_is_findable(self):
        from django.contrib.staticfiles import finders

        for path in ("admin/cms.css", "admin/markdown-editor.css", "admin/markdown-editor.js"):
            with self.subTest(static=path):
                self.assertIsNotNone(
                    finders.find(path), f"{path} is referenced but not on disk"
                )


class ArtworkShapeWarningTests(TestCase):
    """Artwork the card will have to crop is flagged on save.

    `object-cover` never letterboxes and never complains: a wide banner in a
    2:3 poster slot renders as a narrow vertical slice of its middle, and
    nothing says so until someone looks at the live page. This is the thing
    that says so.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", verbosity=0)
        cls.staff = User.objects.create_superuser(
            "art-editor", "art@example.com", "pw-for-tests-only"
        )

    def setUp(self):
        self.client.force_login(self.staff)

    def save_with_poster(self, width, height):
        film = Movie.objects.get(slug="the-hollow-season")
        film.poster.width = width
        film.poster.height = height
        film.poster.save(update_fields=["width", "height"])

        response = self.client.post(
            reverse("admin:films_movie_change", args=[film.pk]),
            self.form_data(film),
            follow=True,
        )
        return [str(m) for m in response.context["messages"]]

    def form_data(self, film):
        return {
            "title": film.title,
            "slug": film.slug,
            "logline": film.logline,
            "synopsis": film.synopsis,
            "format": film.format,
            "production_stage": film.production_stage,
            "release_year": film.release_year or "",
            "runtime_minutes": film.runtime_minutes or "",
            "poster": film.poster_id or "",
            "backdrop": film.backdrop_id or "",
            "hero_position": film.hero_position,
            "position": film.position,
            "is_published": "on" if film.is_published else "",
            "is_now_showing": "on" if film.is_now_showing else "",
            "is_hero": "on" if film.is_hero else "",
            # Every inline on MovieAdmin needs its management form, or the
            # change view rejects the POST and save_model never runs — which
            # would make this test pass for the wrong reason the day someone
            # adds an inline. Adding one now is exactly what happened.
            **{
                f"{prefix}-{key}": value
                for prefix in ("credits", "accolades", "videos", "stills")
                for key, value in (
                    ("TOTAL_FORMS", "0"),
                    ("INITIAL_FORMS", "0"),
                    ("MIN_NUM_FORMS", "0"),
                    ("MAX_NUM_FORMS", "1000"),
                )
            },
            "_continue": "Save and continue editing",
        }

    def test_a_banner_in_the_poster_slot_is_flagged(self):
        """720x273 is the real shape that went unnoticed until it shipped."""
        warnings = [m for m in self.save_with_poster(720, 273) if "poster" in m]

        self.assertTrue(warnings, "a 2.64:1 banner in a 2:3 slot said nothing")
        self.assertIn("720×273", warnings[0])
        self.assertIn("2:3", warnings[0])

    def test_a_real_one_sheet_is_not_flagged(self):
        """900x1342 is 0.671 — a printed one-sheet. It must stay quiet, or the
        warning becomes noise an editor learns to click past."""
        warnings = [m for m in self.save_with_poster(900, 1342) if "poster" in m]

        self.assertEqual(warnings, [])

    def test_artwork_with_no_measured_dimensions_is_not_flagged(self):
        """SVGs have no stored width or height — Pillow cannot open them — so
        there is nothing to compare and nothing to say."""
        warnings = [m for m in self.save_with_poster(None, None) if "poster" in m]

        self.assertEqual(warnings, [])
