from django.contrib import admin

from core.widgets import MarkdownBodyMixin, ViewOnSiteMixin
from pages.models import LegalDocument, Page, SectionRoot


class BasePageAdmin(MarkdownBodyMixin, ViewOnSiteMixin, admin.ModelAdmin):
    list_display = ("title", "path", "kind", "is_published", "alias_target", "position")
    list_editable = ("position",)
    list_filter = ("kind", "is_published")
    search_fields = ("title", "path", "intro", "body")
    readonly_fields = ("created_at", "updated_at")

    fieldsets = (
        (
            None,
            {
                "fields": ("title", "path", "kind", "is_published"),
                "description": (
                    "<strong>Path must match the site's own routes exactly</strong>: "
                    "a leading slash, no trailing slash, <code>/</code> for home. "
                    "Changing it moves every navigation and footer link that points here."
                ),
            },
        ),
        ("Content", {"fields": ("intro", "body", "hero")}),
        (
            "Legal",
            {
                "fields": ("effective_date",),
                "description": 'Shown as the "last updated" line on legal documents.',
                "classes": ("collapse",),
            },
        ),
        ("SEO", {"fields": ("seo_title", "seo_description"), "classes": ("collapse",)}),
        (
            "Advanced",
            {
                "fields": ("parent", "slug", "alias_of", "position", "created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )

    @admin.display(description="Alias of")
    def alias_target(self, obj):
        return obj.alias_of.path if obj.alias_of else "—"


@admin.register(Page)
class PageAdmin(BasePageAdmin):
    pass


class KindScopedAdmin(BasePageAdmin):
    """A changelist narrowed to one kind, so an editor is not hunting."""

    kind = None

    def get_queryset(self, request):
        return super().get_queryset(request).filter(kind=self.kind)

    def get_changeform_initial_data(self, request):
        return {"kind": self.kind}


@admin.register(LegalDocument)
class LegalDocumentAdmin(KindScopedAdmin):
    kind = Page.Kind.LEGAL
    list_display = ("title", "path", "effective_date", "is_published")
    list_editable = ()


@admin.register(SectionRoot)
class SectionRootAdmin(KindScopedAdmin):
    kind = Page.Kind.SECTION
    list_display = ("title", "path", "is_published", "position")
    list_editable = ("position",)
