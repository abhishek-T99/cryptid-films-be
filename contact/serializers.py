"""Two per-desk request serializers over one table.

The honeypot and the signed submission token are `write_only` serializer
fields, never columns — they are transport-level anti-forgery, not data worth
keeping.
"""

from django.utils import timezone
from rest_framework import serializers

from contact.models import ContactDesk, Submission
from core.signing import SubmissionTokenError, verify_submission_token
from films.models import Movie


class ContactDeskSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="key")

    class Meta:
        model = ContactDesk
        fields = ["id", "title", "description", "body", "is_form"]


class BaseSubmissionSerializer(serializers.ModelSerializer):
    # Anti-forgery, never stored.
    submission_token = serializers.CharField(write_only=True)
    # A real person never fills this in — it is hidden from them. A bot that
    # fills every field does.
    website = serializers.CharField(
        write_only=True, required=False, allow_blank=True, default=""
    )

    consent = serializers.BooleanField()

    class Meta:
        model = Submission
        fields = ["name", "email", "organisation", "phone", "message", "consent",
                  "submission_token", "website"]

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError(
                "We need your permission to store these details and reply to you."
            )
        return value

    def validate(self, attrs):
        """Decide spam here; the view turns the verdict into a status.

        A filled honeypot or an implausibly fast completion is NOT rejected —
        see the view for why a 400 would be worse than a 201.
        """
        attrs["_is_spam"] = bool(attrs.get("website"))

        try:
            verify_submission_token(
                attrs.get("submission_token", ""), now=timezone.now()
            )
        except SubmissionTokenError as exc:
            message = str(exc)
            if "too quickly" in message:
                attrs["_is_spam"] = True
            else:
                # A missing, tampered or expired token IS a hard error: the
                # client can recover by re-fetching the desks endpoint.
                raise serializers.ValidationError({"submission_token": message})

        return attrs


class EnquirySubmissionSerializer(BaseSubmissionSerializer):
    class Meta(BaseSubmissionSerializer.Meta):
        fields = BaseSubmissionSerializer.Meta.fields + [
            "project_type",
            "budget_range",
            "timeline",
        ]


class PressSubmissionSerializer(BaseSubmissionSerializer):
    # Resolved against the catalogue rather than accepted as free text.
    movie_slug = serializers.SlugField(write_only=True, required=False, allow_blank=True)

    class Meta(BaseSubmissionSerializer.Meta):
        fields = BaseSubmissionSerializer.Meta.fields + [
            "outlet",
            "request_type",
            "deadline",
            "movie_slug",
        ]

    def validate_request_type(self, value):
        if value and value not in Submission.RequestType.values:
            raise serializers.ValidationError("Unknown request type.")
        return value

    def validate_movie_slug(self, value):
        if value and not Movie.objects.live().filter(slug=value).exists():
            raise serializers.ValidationError("No published film has that slug.")
        return value


class SubmissionReceiptSerializer(serializers.Serializer):
    """What a successful POST returns. Deliberately minimal.

    It does NOT echo the stored row: a spam submission is accepted with 201
    and the response must look identical to a genuine one.
    """

    received = serializers.BooleanField()
    message = serializers.CharField()
