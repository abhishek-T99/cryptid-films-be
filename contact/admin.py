from django.contrib import admin

from contact.models import ContactDesk, Submission


@admin.register(ContactDesk)
class ContactDeskAdmin(admin.ModelAdmin):
    list_display = ("title", "key", "routing_email", "is_form", "position")
    list_editable = ("routing_email", "position")


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    """The inbox.

    Rows arrive only through the API, so this is read-only apart from `status`
    — an editor triages, never authors.
    """

    list_display = ("name", "desk", "email", "organisation", "status", "created_at")
    list_editable = ("status",)
    list_filter = ("desk", "status", "created_at")
    search_fields = ("name", "email", "organisation", "message", "outlet")
    date_hierarchy = "created_at"
    actions = ["mark_as_spam", "mark_as_replied"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields if f.name != "status"]

    def has_add_permission(self, request):
        # Submissions arrive through the public API, never by hand.
        return False

    @admin.action(description="Mark selected as spam")
    def mark_as_spam(self, request, queryset):
        updated = queryset.update(status=Submission.Status.SPAM)
        self.message_user(request, f"{updated} marked as spam.")

    @admin.action(description="Mark selected as replied")
    def mark_as_replied(self, request, queryset):
        updated = queryset.update(status=Submission.Status.REPLIED)
        self.message_user(request, f"{updated} marked as replied.")
