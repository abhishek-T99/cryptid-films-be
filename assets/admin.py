from django.contrib import admin
from django.utils.html import format_html, format_html_join

from assets.models import Asset


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = ("__str__", "preview", "kind", "dimensions", "has_file", "created_at")
    list_filter = ("kind",)
    search_fields = ("title", "alt", "src_fallback", "credit")
    readonly_fields = ("preview", "used_by", "kind", "created_at", "updated_at")

    fieldsets = (
        (
            None,
            {
                "fields": ("title", "file", "src_fallback", "preview"),
                "description": (
                    "Upload a file, or leave it empty and set <em>src fallback</em> to a "
                    "path the frontend already serves from its <code>public/</code> "
                    "directory — that is how the API returns the same string the site "
                    "ships today, before anything has been uploaded."
                ),
            },
        ),
        (
            "Accessibility",
            {
                "fields": ("alt",),
                "description": (
                    "Leave <em>alt</em> empty for decorative images. Empty is a "
                    "deliberate value, not a missing one."
                ),
            },
        ),
        (
            "Dimensions",
            {
                "fields": ("width", "height"),
                "description": (
                    "Filled in automatically for PNG/JPEG/WebP/AVIF uploads. "
                    "<strong>SVGs must be typed in by hand</strong> — an SVG has no "
                    "intrinsic pixel size, and the site passes these straight to the "
                    "image tag to reserve space while it loads."
                ),
            },
        ),
        (
            "Where this is used",
            {
                "fields": ("used_by",),
                "description": (
                    "Check this before deleting. Posters and logos are cleared "
                    "to empty if their image goes, and film stills refuse to "
                    "delete at all."
                ),
            },
        ),
        ("Provenance", {"fields": ("credit", "kind", "created_at", "updated_at")}),
    )

    @admin.display(description="Preview")
    def preview(self, obj):
        src = obj.file.url if obj.file else obj.src_fallback
        if not src:
            return "—"
        return format_html(
            '<img src="{}" style="max-height:80px;max-width:160px;'
            'background:#1a1a1f;padding:4px;border-radius:4px" />',
            src,
        )

    @admin.display(description="Size")
    def dimensions(self, obj):
        if obj.width and obj.height:
            return f"{obj.width}x{obj.height}"
        return "—"

    @admin.display(boolean=True, description="Uploaded")
    def has_file(self, obj):
        return bool(obj.file)

    @admin.display(description="Used by")
    def used_by(self, obj):
        """Every object pointing at this asset.

        Walks the relations rather than listing them by hand: every FK to
        Asset sets `related_name="+"`, so there is no reverse accessor to
        use, but `get_fields(include_hidden=True)` still reports them — which
        means a new FK added later shows up here without anyone remembering
        to update this method.
        """
        if obj.pk is None:
            return "—"

        rows = []
        for relation in obj._meta.get_fields(include_hidden=True):
            if not (relation.auto_created and relation.is_relation):
                continue
            model = relation.related_model
            if model is None:
                continue
            users = model._default_manager.filter(**{relation.field.name: obj})[:20]
            for user in users:
                rows.append(
                    f"{model._meta.verbose_name.capitalize()}: {user} "
                    f"({relation.field.verbose_name})"
                )

        if not rows:
            return "Nothing — safe to delete."
        return format_html(
            "<ul style='margin:0;padding-left:1.1rem'>{}</ul>",
            format_html_join("", "<li>{}</li>", ((row,) for row in rows)),
        )
