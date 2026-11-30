"""The CMS: Django's admin, grouped and briefed for a non-developer editor.

WHY A SUBCLASS AND NOT JUST TEMPLATE OVERRIDES: the index needs real data —
how many drafts are waiting, how many enquiries are unread — and that has to
come from a view, not a template. Subclassing also keeps every existing
`@admin.register` working untouched, because `AdminConfig.default_site` makes
this class *be* `admin.site`.

THE SECTIONS ARE THE POINT. Django groups the index by app label, which is a
fact about the codebase, not about the job: "chrome", "films" and "pages" mean
nothing to someone who just wants to change the homepage. The spec below
regroups the same models under headings an editor already has words for, and
is built FROM `get_app_list()` so a model the user cannot see stays invisible.
"""

from django.contrib import admin
from django.contrib.admin.apps import AdminConfig
from django.urls import reverse

# (heading, blurb, ["app_label.ModelName", ...]) in the order they appear.
# A model listed here but not registered — or not permitted — is skipped
# rather than crashing, so this never becomes a second place to keep in sync.
SECTIONS = [
    (
        "Films",
        "The catalogue, and what the homepage leads with.",
        ["films.Movie", "films.HomeRail"],
    ),
    (
        "Pages & services",
        "Written content: page bodies, the service list, legal documents.",
        [
            "pages.Page",
            "services.ServiceOffering",
            "services.ServiceBucket",
            "pages.LegalDocument",
            "pages.SectionRoot",
        ],
    ),
    (
        "Media",
        "Every image the site shows. Upload once, use anywhere.",
        ["assets.Asset"],
    ),
    (
        "Navigation & footer",
        "The menus, the footer columns and the social links. Changes here "
        "show on every page of the site.",
        [
            "chrome.NavItem",
            "chrome.NavGroup",
            "chrome.FooterColumn",
            "chrome.SocialLink",
            "chrome.LegalLink",
            "chrome.SiteSettings",
        ],
    ),
    (
        "Enquiries",
        "Messages sent through the contact form, and the desks they go to.",
        ["contact.Submission", "contact.ContactDesk"],
    ),
    (
        "Accounts",
        "Who can sign in to this CMS.",
        ["auth.User", "auth.Group"],
    ),
]


class CryptidAdminSite(admin.AdminSite):
    site_header = "Cryptid Films"
    site_title = "Cryptid Films CMS"
    index_title = "What would you like to change?"

    # Shown on the login page and in the header, so the CMS does not announce
    # itself as "Django administration" to the studio.
    site_url = "/"

    def each_context(self, request):
        context = super().each_context(request)
        context["cms_name"] = "Cryptid Films CMS"
        return context

    def index(self, request, extra_context=None):
        app_list = self.get_app_list(request)

        # Flatten to "app_label.ObjectName" so the spec can address models
        # without importing them — and so permissions are already applied.
        available = {
            f"{app['app_label']}.{model['object_name']}": model
            for app in app_list
            for model in app["models"]
        }

        sections = []
        for heading, blurb, keys in SECTIONS:
            entries = []
            for key in keys:
                model = available.get(key)
                if model is None:
                    continue
                entries.append({**model, "count": self._count(model)})
            if entries:
                sections.append(
                    {"heading": heading, "blurb": blurb, "models": entries}
                )

        # Anything registered but not placed in a section still has to appear,
        # or adding a model would silently hide it from the only UI that edits
        # it. This is the safety net for a spec that drifts.
        placed = {key for _, _, keys in SECTIONS for key in keys}
        leftovers = [
            {**model, "count": self._count(model)}
            for key, model in available.items()
            if key not in placed
        ]
        if leftovers:
            sections.append(
                {
                    "heading": "Everything else",
                    "blurb": "Not yet sorted into a section above.",
                    "models": leftovers,
                }
            )

        return super().index(
            request,
            extra_context={
                "cms_sections": sections,
                "cms_attention": self.attention(request),
                **(extra_context or {}),
            },
        )

    @staticmethod
    def _count(model_dict):
        """Row count for a model the user may list, or None if not countable."""
        model = model_dict.get("model")
        if model is None:
            return None
        try:
            return model._default_manager.count()
        except Exception:
            # A count must never be the reason the CMS front page 500s.
            return None

    def attention(self, request):
        """The short list of things actually waiting on a person.

        Deliberately not "statistics". Every row here is something an editor
        can act on, and the panel disappears entirely when there is nothing.
        """
        items = []

        # Imported here, not at module scope: this module is imported from
        # AppConfig.default_site, which Django resolves before the app
        # registry is ready.
        from contact.models import Submission
        from films.models import Movie
        from pages.models import Page
        from services.models import ServiceOffering

        drafts = [
            ("pages", "page", Page),
            ("films", "movie", Movie),
            ("services", "serviceoffering", ServiceOffering),
        ]
        for app_label, model_name, model in drafts:
            if not request.user.has_perm(f"{app_label}.change_{model_name}"):
                continue
            count = model.objects.filter(is_published=False).count()
            if count:
                # Singular when there is one of them. "1 unpublished movies"
                # is the kind of detail that makes a tool feel unfinished.
                noun = (
                    model._meta.verbose_name
                    if count == 1
                    else model._meta.verbose_name_plural
                )
                items.append(
                    {
                        "label": f"{count} unpublished {noun}",
                        # reverse(), not a built path: the CMS mount point
                        # is configurable, and a hand-built URL would quietly
                        # 404 the day anyone moves it.
                        "url": (
                            reverse(
                                f"{self.name}:{app_label}_{model_name}_changelist"
                            )
                            + "?is_published__exact=0"
                        ),
                    }
                )

        if request.user.has_perm("contact.change_submission"):
            new = Submission.objects.filter(status=Submission.Status.NEW).count()
            if new:
                items.append(
                    {
                        "label": f"{new} unread {'enquiry' if new == 1 else 'enquiries'}",
                        "url": (
                            reverse(f"{self.name}:contact_submission_changelist")
                            + "?status__exact=new"
                        ),
                    }
                )

        return items


class CryptidAdminConfig(AdminConfig):
    """Installs the site above as `admin.site`.

    Named in INSTALLED_APPS *instead of* "django.contrib.admin". Every
    `@admin.register(...)` in this project registers against `admin.site`, so
    swapping the site class here rebrands and regroups the whole CMS without
    touching a single ModelAdmin.

    It lives here rather than in `core/apps.py` because Django scans
    `<app>.apps` for the app's own default config, and two AppConfig classes
    in that module is an error ("declares more than one default AppConfig").
    """

    default_site = "core.admin_site.CryptidAdminSite"
