from django.contrib import admin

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


class StudioAddressLineInline(admin.TabularInline):
    model = StudioAddressLine
    extra = 1


@admin.register(SiteSettings)
class SiteSettingsAdmin(admin.ModelAdmin):
    inlines = [StudioAddressLineInline]
    fieldsets = (
        ("Brand", {"fields": ("brand_name", "brand_suffix", "brand_href", "brand_logo")}),
        ("Header call to action", {"fields": ("cta_label", "cta_href")}),
        (
            "Footer invitation",
            {"fields": ("promo_eyebrow", "promo_title", "promo_link_label", "promo_link_href")},
        ),
        (
            "Studio",
            {
                "fields": ("studio_name", "studio_blurb", "studio_email", "studio_phone"),
                "description": "The phone number is required: the footer builds a tel: link from it.",
            },
        ),
        (
            "Where the studio is",
            {
                "fields": (
                    "latitude",
                    "longitude",
                    "map_zoom",
                    "opening_hours",
                    "directions",
                ),
                "description": (
                    "Drives the map on the Visit page. Clear BOTH coordinates and "
                    "the page shows no map at all, which is better than a pin in "
                    "the wrong place. Opening hours take one entry per line."
                ),
            },
        ),
        ("Social", {"fields": ("social_title",)}),
    )

    def has_add_permission(self, request):
        # Singleton: there is one site.
        return not SiteSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


class NavGroupInline(admin.TabularInline):
    model = NavGroup
    extra = 0
    fields = ("key", "title", "position")


class NavFeatureInline(admin.StackedInline):
    model = NavFeature
    extra = 0
    max_num = 1
    fields = (
        "movie",
        "eyebrow_override",
        "title_override",
        "meta_override",
        "href_override",
        "image_override",
    )
    verbose_name_plural = "Featured card (leave empty for a two-column panel)"
    classes = ("collapse",)

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        formset.form.base_fields["movie"].help_text = (
            "Link a film and the card tracks it — changing that film's stage "
            "updates the menu. Leave the overrides empty unless this card is "
            "promoting something that is not a film."
        )
        return formset


@admin.register(NavItem)
class NavItemAdmin(admin.ModelAdmin):
    list_display = ("label", "slug", "href_override", "group_count", "has_feature", "position")
    list_editable = ("position",)
    prepopulated_fields = {"slug": ("label",)}
    inlines = [NavGroupInline, NavFeatureInline]

    @admin.display(description="Groups")
    def group_count(self, obj):
        return obj.groups.count()

    @admin.display(boolean=True, description="Featured")
    def has_feature(self, obj):
        return NavFeature.objects.filter(item=obj).exists()


class NavLinkInline(admin.TabularInline):
    model = NavLink
    extra = 0
    fields = ("key", "label", "href_override", "description", "position")


@admin.register(NavGroup)
class NavGroupAdmin(admin.ModelAdmin):
    list_display = ("title", "item", "key", "position")
    list_editable = ("position",)
    list_filter = ("item",)
    inlines = [NavLinkInline]


class FooterLinkInline(admin.TabularInline):
    model = FooterLink
    extra = 0
    fields = ("key", "label", "href_override", "badge", "position")


@admin.register(FooterColumn)
class FooterColumnAdmin(admin.ModelAdmin):
    list_display = ("title", "key", "link_count", "position")
    list_editable = ("position",)
    inlines = [FooterLinkInline]

    @admin.display(description="Links")
    def link_count(self, obj):
        return obj.links.count()


@admin.register(SocialLink)
class SocialLinkAdmin(admin.ModelAdmin):
    list_display = ("label", "handle", "icon", "url", "position")
    list_editable = ("position",)


@admin.register(LegalLink)
class LegalLinkAdmin(admin.ModelAdmin):
    list_display = ("label_override", "key", "href_override", "position")
    list_editable = ("position",)
