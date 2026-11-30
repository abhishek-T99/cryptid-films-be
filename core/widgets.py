"""Editing widgets for the CMS.

Hand-rolled rather than a dependency. The body fields are Markdown — a
decision made when the content model was designed, because the API never
stores HTML and the frontend renders with raw HTML disabled — so what an
editor needs is a few buttons that insert Markdown syntax, not a WYSIWYG
that would produce HTML this project deliberately refuses to accept.
"""

from django import forms


class MarkdownEditor(forms.Textarea):
    """A textarea with a Markdown toolbar and a live character count.

    No parsing happens here: the toolbar wraps or prefixes the selection and
    nothing more. Rendering is the frontend's job, which keeps exactly one
    Markdown implementation in the system.
    """

    # Resolved by the FORM renderer, which is a standalone DjangoTemplates
    # engine with APP_DIRS — it does NOT read TEMPLATES["DIRS"]. Hence the
    # template lives in core/templates/, not the project templates/ dir.
    template_name = "admin/widgets/markdown_editor.html"

    class Media:
        css = {"all": ("admin/markdown-editor.css",)}
        js = ("admin/markdown-editor.js",)

    def __init__(self, attrs=None):
        defaults = {"rows": 18, "class": "cms-markdown vLargeTextField"}
        defaults.update(attrs or {})
        super().__init__(defaults)


class MarkdownBodyMixin:
    """Gives the named fields the Markdown toolbar, and nothing else.

    Deliberately not `formfield_overrides = {models.TextField: ...}`: that
    would catch every long text field on the model — synopses, internal
    notes — and imply they are Markdown when the frontend renders them as
    plain text.
    """

    markdown_fields = ("body",)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name in self.markdown_fields:
            kwargs["widget"] = MarkdownEditor
        return super().formfield_for_dbfield(db_field, request, **kwargs)


class ViewOnSiteMixin:
    """Adds a working "View on site" button to a ModelAdmin.

    The CMS and the public site are different origins in production
    (api.cryptidfilms.com and cryptidfilms.com), so Django's default — which
    assumes `get_absolute_url` is a path on this host — would send an editor
    to a URL the API does not serve.

    The admin only shows the button when the object has a path, so a draft
    with no route yet does not offer a link to a 404.
    """

    def view_on_site(self, obj):
        from django.conf import settings

        path = getattr(obj, "path", None)
        if not path:
            return None
        return f"{settings.SITE_BASE_URL}{path}"
