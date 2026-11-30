"""Not a test of behaviour: a way to LOOK at the CMS.

Run explicitly with
    manage.py test core.tests_preview --tag=preview
to write the rendered dashboard to static/admin/_preview.html so it can be
opened in a browser with the real stylesheet attached. It is tagged so it
never runs as part of the suite, and it asserts nothing.
"""

import pathlib

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, tag
from django.urls import reverse


@tag("preview")
class RenderPreview(TestCase):
    def test_write_dashboard_html(self):
        for command in ("seed_catalogue", "seed_pages", "seed_chrome", "seed_services"):
            call_command(command, verbosity=0)

        from films.models import Movie

        film = Movie.objects.first()
        film.is_published = False
        film.save()

        user = User.objects.create_superuser("preview", "p@example.com", "x")
        self.client.force_login(user)

        out = pathlib.Path("static/admin/_preview.html")
        out.write_text(
            self.client.get(reverse("admin:index")).content.decode(), encoding="utf-8"
        )
        print(f"PREVIEW_WRITTEN {out}")
