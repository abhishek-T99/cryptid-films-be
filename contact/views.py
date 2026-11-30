"""The only anonymous write path on the site.

Four protections, each covering a different failure:

  CsrfProtected   stops a cross-site form POST while cookies are available.
  Signed token    origin-independent, so the write path stays defensible even
                  in the topology where cookie CSRF cannot work at all.
  Throttle        5/hour per client, keyed on REMOTE_ADDR (NUM_PROXIES is set
                  explicitly, or a forged X-Forwarded-For defeats it).
  Honeypot+timing accepted silently rather than rejected — see below.
"""

from functools import partial

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from contact.models import ContactDesk, Submission, hash_ip
from contact.notifications import notify_submission
from contact.serializers import (
    ContactDeskSerializer,
    EnquirySubmissionSerializer,
    PressSubmissionSerializer,
    SubmissionReceiptSerializer,
)
from core.permissions import CsrfProtected
from core.signing import issue_submission_token
from films.models import Movie

RECEIPT = {
    "received": True,
    "message": "Thank you — we have your message and will be in touch.",
}


class ContactDeskListView(APIView):
    """The four desks, and the mint for the submission token.

    The token is minted HERE rather than in /api/navigation/ because that
    endpoint carries an ETag: a 304 returns no body, so the client would
    replay a cached payload holding a stale token and every revalidated page
    load would 400 the form. This endpoint is `no-store` for the same reason.
    """

    permission_classes = [AllowAny]
    pagination_class = None
    filter_backends = []

    @extend_schema(
        tags=["contact"],
        summary="Contact desks",
        description=(
            "The four desks, and a short-lived signed token that the two form "
            "endpoints require. Never cached."
        ),
        responses={200: ContactDeskSerializer(many=True)},
    )
    def get(self, request):
        desks = ContactDeskSerializer(
            ContactDesk.objects.all(), many=True, context={"request": request}
        ).data

        response = Response(
            {"desks": desks, "submission_token": issue_submission_token(timezone.now())}
        )
        response["Cache-Control"] = "no-store"
        return response


class BaseSubmissionView(APIView):
    """Shared policy for both form endpoints."""

    permission_classes = [AllowAny, CsrfProtected]
    throttle_scope = "contact"
    pagination_class = None
    filter_backends = []

    desk = None
    serializer_class = None

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)

        is_spam = data.pop("_is_spam", False)
        data.pop("submission_token", None)
        data.pop("website", None)

        movie_slug = data.pop("movie_slug", "")
        if movie_slug:
            data["movie"] = Movie.objects.filter(slug=movie_slug).first()

        with transaction.atomic():
            submission = Submission.objects.create(
                desk=self.desk,
                status=Submission.Status.SPAM if is_spam else Submission.Status.NEW,
                remote_ip_hash=hash_ip(self._client_ip(request)),
                user_agent=request.META.get("HTTP_USER_AGENT", "")[:320],
                **data,
            )

            if not is_spam:
                # All three parts are load-bearing.
                #
                # atomic(): outside a block, on_commit runs the callback
                # IMMEDIATELY and synchronously — DATABASES carries no
                # ATOMIC_REQUESTS, so without this the "deferred" send is not
                # deferred at all.
                #
                # robust=True: a raising callback is otherwise re-raised after
                # commit and 500s the submitter on a row that is already
                # saved — stored, told it failed, and likely to resubmit.
                transaction.on_commit(
                    partial(notify_submission, submission.pk), robust=True
                )

        # Identical response either way. A 400 on a filled honeypot tells a bot
        # exactly which field to leave blank next time; a silent 201 tells it
        # nothing and costs one row an editor can filter out.
        return Response(RECEIPT, status=status.HTTP_201_CREATED)

    @staticmethod
    def _client_ip(request):
        return request.META.get("REMOTE_ADDR", "")


@extend_schema(
    tags=["contact"],
    summary="Submit a project enquiry",
    request=EnquirySubmissionSerializer,
    responses={
        201: SubmissionReceiptSerializer,
        400: SubmissionReceiptSerializer,
        403: SubmissionReceiptSerializer,
        429: SubmissionReceiptSerializer,
    },
)
class EnquirySubmissionView(BaseSubmissionView):
    desk = Submission.Desk.ENQUIRY
    serializer_class = EnquirySubmissionSerializer


@extend_schema(
    tags=["contact"],
    summary="Submit a press request",
    request=PressSubmissionSerializer,
    responses={
        201: SubmissionReceiptSerializer,
        400: SubmissionReceiptSerializer,
        403: SubmissionReceiptSerializer,
        429: SubmissionReceiptSerializer,
    },
)
class PressSubmissionView(BaseSubmissionView):
    desk = Submission.Desk.PRESS
    serializer_class = PressSubmissionSerializer
