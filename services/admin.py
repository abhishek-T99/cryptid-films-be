from django.contrib import admin

from core.widgets import MarkdownBodyMixin, ViewOnSiteMixin
from services.models import ServiceBucket, ServiceOffering


class ServiceOfferingInline(admin.TabularInline):
    model = ServiceOffering
    extra = 0
    fields = ("slug", "label", "summary", "position", "is_published")


@admin.register(ServiceBucket)
class ServiceBucketAdmin(admin.ModelAdmin):
    list_display = ("title", "key", "offering_count", "position")
    list_editable = ("position",)
    inlines = [ServiceOfferingInline]

    @admin.display(description="Offerings")
    def offering_count(self, obj):
        return obj.offerings.count()


@admin.register(ServiceOffering)
class ServiceOfferingAdmin(MarkdownBodyMixin, ViewOnSiteMixin, admin.ModelAdmin):
    list_display = ("label", "slug", "bucket", "is_published", "position")
    list_editable = ("position",)
    list_filter = ("bucket", "is_published")
    search_fields = ("label", "slug", "summary", "body")
    prepopulated_fields = {"slug": ("label",)}
    fieldsets = (
        (
            None,
            {
                "fields": ("label", "slug", "bucket", "is_published"),
                "description": (
                    "<strong>The slug is the route</strong>: /services/&lt;slug&gt;. "
                    "Changing it moves the page and any navigation link bound to it."
                ),
            },
        ),
        (
            "Content",
            {
                "fields": ("summary", "body", "hero"),
                "description": (
                    "<em>Summary</em> is the one-liner shown under the label in the "
                    "menu. <em>Body</em> is optional long-form copy, Markdown, and "
                    "ships empty."
                ),
            },
        ),
        ("Advanced", {"fields": ("position",), "classes": ("collapse",)}),
    )
