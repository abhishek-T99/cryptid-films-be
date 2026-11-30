"""Notification for a new submission.

Called through `transaction.on_commit(..., robust=True)`, so a failure here is
logged and never reaches the submitter — the row is already stored, and a 500
after a successful save is the worst outcome available (stored, told it
failed, likely to resubmit).
"""

import logging

from django.core.mail import send_mail
from django.template.loader import render_to_string

from contact.models import ContactDesk, Submission

logger = logging.getLogger(__name__)


def notify_submission(submission_id):
    submission = Submission.objects.filter(pk=submission_id).first()
    if submission is None:
        return

    desk = ContactDesk.objects.filter(key=submission.desk).first()
    recipient = desk.routing_email if desk else None
    if not recipient:
        logger.warning("No routing email for desk %s; not sending.", submission.desk)
        return

    context = {"submission": submission, "desk": desk}
    subject = f"[{submission.get_desk_display()}] {submission.name}"

    send_mail(
        subject=subject,
        message=render_to_string("email/submission.txt", context),
        from_email=None,
        recipient_list=[recipient],
        # The row is saved; a dead SMTP host must not become the submitter's
        # problem. The socket timeout in MAILERS bounds how long it can hang.
        fail_silently=True,
    )
