from django.contrib import admin

from core.widgets import MarkdownBodyMixin
from people.models import Achievement, Person


class AchievementInline(admin.TabularInline):
    model = Achievement
    extra = 0
    fields = ("outcome", "body", "award", "category", "year", "position")
    ordering = ("position", "pk")
    verbose_name_plural = "Achievements"


@admin.register(Person)
class PersonAdmin(MarkdownBodyMixin, admin.ModelAdmin):
    """The studio roster.

    `has_profile` is shown in the changelist and is NOT editable: it is
    derived from whether a bio has been written. Making it a checkbox would
    let someone publish a profile page with nothing on it.
    """

    markdown_fields = ("bio",)

    list_display = ("name", "role", "department", "has_profile", "is_published", "position")
    list_editable = ("position",)
    list_filter = ("department", "is_published")
    search_fields = ("name", "role", "bio")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [AchievementInline]
    readonly_fields = ("created_at", "updated_at")

    fieldsets = (
        (None, {"fields": ("name", "slug", "role", "department", "photo")}),
        (
            "Profile",
            {
                "fields": ("bio",),
                "description": (
                    "<strong>Writing a bio is what gives this person a page.</strong> "
                    "Leave it empty and they still appear in the team grid, just "
                    "without a link — which is the right answer for crew nobody "
                    "has written about yet."
                ),
            },
        ),
        ("Publishing", {"fields": ("is_published", "position", "created_at", "updated_at")}),
    )

    @admin.display(boolean=True, description="Has a page")
    def has_profile(self, obj):
        return obj.has_profile
