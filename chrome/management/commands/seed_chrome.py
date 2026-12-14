"""Load the chrome tables from the frozen contract.

Reads `core/fixtures/chrome_contract.json` — the same file the equality gate
asserts against — so the seed and the test cannot drift apart.

IDEMPOTENT, via `update_or_create` on natural keys (slug / key). M3 runs this
a second time to attach the Page foreign keys once that app exists, so a
re-run must not duplicate rows or renumber positions.

Assets are seeded with `src_fallback` set to the literal path the frontend
already serves and NO file uploaded, so the payload matches the shipped
modules exactly on day one.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from django.apps import apps

from assets.models import Asset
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
    StudioAddressLine,
)

CONTRACT = Path(__file__).resolve().parents[3] / "core" / "fixtures" / "chrome_contract.json"


# --- Where the studio is --------------------------------------------------
# NOT read from the contract fixture: the fixture is a snapshot of the
# frontend's frozen footer payload, and these fields are deliberately absent
# from it (see SiteSettings — adding keys there would break the equality
# gate on every page). They are seeded here instead.
#
# NO COORDINATES ON PURPOSE. The only address on record is ward-level
# ("Chauni-13", from the Wheels on the Bus press kit), and guessing from it
# put the pin inside the Chhauni army cantonment — a precise-looking claim
# that happened to be wrong. Opening hours were left to the client for the
# same reason; a map pin is no different. Enter the real latitude and
# longitude in the CMS and the map appears; until then the page shows the
# address and no map, which is the honest state.
LOCATION = {
    "latitude": None,
    "longitude": None,
    "map_zoom": 15,
}

# Left EMPTY on purpose. Opening hours and directions for a real business are
# facts, not copy to be invented — the Visit page simply omits each section
# until someone fills it in.
PROVIDED_BY_CLIENT = {
    "opening_hours": "",
    "directions": "",
}


class Command(BaseCommand):
    help = "Seed the navigation and footer tables from the frozen contract fixture."

    def handle(self, *args, **options):
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        nav, footer = contract["navigation"], contract["footer"]

        with transaction.atomic():
            settings_row = self._seed_settings(nav, footer)
            self._seed_address(settings_row, footer["studio"]["address"])
            self._seed_menu(nav["menu"])
            self._seed_footer_columns(footer["columns"])
            self._seed_social(footer["social"])
            self._seed_legal(footer["legal"])
            attached = self._attach_pages()

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded chrome: {NavItem.objects.count()} nav items, "
                f"{NavLink.objects.count()} nav links, "
                f"{FooterColumn.objects.count()} footer columns, "
                f"{SocialLink.objects.count()} social links, "
                f"{attached} links attached to pages."
            )
        )

    # -- page links --------------------------------------------------------

    def _attach_pages(self):
        """Point every link at a Page where one owns that path.

        The literal href is then CLEARED, so `href` derives from `page.path`.
        That is the whole point: leaving the override in place would make the
        foreign key decorative, the equality gate would pass trivially, and
        renaming a page slug would silently strand every link to it.

        Links to routes no Page owns — /movies/features belongs to films,
        /services/sound to services — keep their literal href. The `pages` app
        may not exist at all on an older checkout, which is not an error.
        """
        if not apps.is_installed("pages"):
            return 0

        Page = apps.get_model("pages", "Page")
        by_path = {page.path: page for page in Page.objects.all()}
        attached = 0

        for model in (NavItem, NavLink, FooterLink, LegalLink):
            for row in model.objects.all():
                page = by_path.get(row.href_override)
                if page is None:
                    continue
                row.page = page
                row.href_override = ""
                row.save(update_fields=["page", "href_override"])
                attached += 1

        return attached

    # -- assets ------------------------------------------------------------

    def _asset(self, image, *, title):
        """One Asset per distinct shipped path, matched on src_fallback."""
        asset, _ = Asset.objects.update_or_create(
            src_fallback=image["src"],
            defaults={
                "alt": image.get("alt", ""),
                "width": image.get("width"),
                "height": image.get("height"),
                "title": title,
            },
        )
        return asset

    # -- singleton ---------------------------------------------------------

    def _seed_settings(self, nav, footer):
        brand, cta = nav["brand"], nav["cta"]
        promo, studio = footer["promo"], footer["studio"]

        logo = self._asset(brand["logo"], title="Brand logo")

        # Read BEFORE the write: these two are editor-owned copy, and the seed
        # must not clobber what somebody has typed into the CMS.
        existing = SiteSettings.objects.filter(pk=1).first()
        keep = {
            field: value
            for field, value in PROVIDED_BY_CLIENT.items()
            if not (existing and getattr(existing, field, ""))
        }

        # Once somebody has entered a real pin, the seed must leave it alone.
        # Otherwise the APPROXIMATE coordinates below would be restored on the
        # next run — and this command re-runs on every contract change.
        if not (existing and existing.has_map):
            keep.update(LOCATION)

        settings_row, _ = SiteSettings.objects.update_or_create(
            pk=1,
            defaults={
                "brand_name": brand["name"],
                "brand_suffix": brand["suffix"],
                "brand_href": brand["href"],
                "brand_logo": logo,
                "cta_label": cta["label"],
                "cta_href": cta["href"],
                "promo_eyebrow": promo["eyebrow"],
                "promo_title": promo["title"],
                "promo_link_label": promo["link"]["label"],
                "promo_link_href": promo["link"]["href"],
                "studio_name": studio["name"],
                "studio_blurb": studio["blurb"],
                "studio_email": studio["email"],
                "studio_phone": studio["phone"],
                **keep,
                "social_title": footer["socialTitle"],
            },
        )
        return settings_row

    def _seed_address(self, settings_row, lines):
        for position, text in enumerate(lines):
            StudioAddressLine.objects.update_or_create(
                settings=settings_row,
                text=text,
                defaults={"position": position},
            )
        settings_row.address_lines.exclude(text__in=lines).delete()

    # -- navigation --------------------------------------------------------

    def _seed_menu(self, menu):
        for position, entry in enumerate(menu):
            item, _ = NavItem.objects.update_or_create(
                slug=entry["id"],
                defaults={
                    "label": entry["label"],
                    "href_override": entry["href"],
                    "description": entry["description"],
                    "position": position,
                },
            )
            self._seed_groups(item, entry["groups"])
            self._seed_feature(item, entry.get("featured"))

    def _seed_groups(self, item, groups):
        for position, group_data in enumerate(groups):
            group, _ = NavGroup.objects.update_or_create(
                item=item,
                key=group_data["id"],
                defaults={"title": group_data["title"], "position": position},
            )
            for link_position, link in enumerate(group_data["links"]):
                NavLink.objects.update_or_create(
                    group=group,
                    key=link["id"],
                    defaults={
                        "label": link["label"],
                        "href_override": link["href"],
                        "description": link["description"],
                        "position": link_position,
                    },
                )

            # A link REMOVED from the contract must disappear from the DB too.
            # update_or_create alone only ever adds, so without this the old
            # row survives, /api/navigation/ returns one link too many and the
            # equality gate fails with no obvious cause.
            group.links.exclude(key__in=[l["id"] for l in group_data["links"]]).delete()

    def _seed_feature(self, item, featured):
        if featured is None:
            # The ABSENCE of a row is what serializes `featured: null`, which
            # MegaPanel.jsx branches its column count on.
            NavFeature.objects.filter(item=item).delete()
            return

        # A card already linked to a film DERIVES its content from that film.
        # Re-seeding must not clobber that back to the literal strings, or
        # `seed_chrome` after `seed_catalogue` would silently undo the link.
        existing = NavFeature.objects.filter(item=item).first()
        if existing and existing.movie_id:
            return

        image = self._asset(featured["image"], title=f"{featured['title']} still")
        NavFeature.objects.update_or_create(
            item=item,
            defaults={
                "eyebrow_override": featured["eyebrow"],
                "title_override": featured["title"],
                "meta_override": featured["meta"],
                "href_override": featured["href"],
                "image_override": image,
            },
        )

    # -- footer ------------------------------------------------------------

    def _seed_footer_columns(self, columns):
        for position, column_data in enumerate(columns):
            column, _ = FooterColumn.objects.update_or_create(
                key=column_data["id"],
                defaults={"title": column_data["title"], "position": position},
            )
            for link_position, link in enumerate(column_data["links"]):
                FooterLink.objects.update_or_create(
                    column=column,
                    key=link["id"],
                    defaults={
                        "label": link["label"],
                        "href_override": link["href"],
                        # Absent in the contract means no pill at all.
                        "badge": link.get("badge", ""),
                        "position": link_position,
                    },
                )

    def _seed_social(self, social):
        for position, entry in enumerate(social):
            SocialLink.objects.update_or_create(
                key=entry["id"],
                defaults={
                    "label": entry["label"],
                    "handle": entry["handle"],
                    "url": entry["href"],
                    "icon": entry["icon"],
                    "position": position,
                },
            )

    def _seed_legal(self, legal):
        for position, entry in enumerate(legal):
            LegalLink.objects.update_or_create(
                key=entry["id"],
                defaults={
                    "label_override": entry["label"],
                    "href_override": entry["href"],
                    "position": position,
                },
            )
