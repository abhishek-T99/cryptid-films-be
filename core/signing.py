"""Signed, short-lived tokens for the public contact form.

Why this exists alongside CSRF: the deploy topology is not finally settled
(see docs/BACKEND_PLAN.md). If the frontend ends up on a different registrable
domain to the API, the browser stops sending the session and CSRF cookies and
`CsrfProtected` has nothing to check. This token is origin-independent — it is
minted by a GET the client already makes and echoed back in the POST body — so
it protects the write path in every topology. It is the load-bearing
protection; CSRF is defence in depth on top of it.

It also carries the issue time, which is what lets the form reject a
submission completed implausibly fast. A human does not read four fields and
type a message in under two seconds; a script does.
"""

from django.core import signing

SALT = "cryptid.contact.submission"

# A form left open over lunch should still submit. Beyond this the client
# re-fetches the desks endpoint, which mints a fresh token.
MAX_AGE_SECONDS = 60 * 60 * 2

# Below this, the submission was almost certainly not typed by a person.
MIN_COMPLETION_SECONDS = 2


class SubmissionTokenError(Exception):
    """Raised for an absent, tampered, expired or too-fast token."""


def issue_submission_token(issued_at):
    """Mint a token stamping when the form was served.

    `issued_at` is a datetime supplied by the caller rather than read here, so
    the function stays pure and testable.
    """
    return signing.dumps(
        {"iat": issued_at.timestamp()},
        salt=SALT,
    )


def verify_submission_token(
    token,
    *,
    now,
    min_seconds=MIN_COMPLETION_SECONDS,
    max_age=MAX_AGE_SECONDS,
):
    """Return the seconds taken to complete the form, or raise.

    Raises SubmissionTokenError for a missing, tampered or expired token, and
    for one returned implausibly fast. The caller turns that into a 400.

    Two different clocks are at work, deliberately:

    - EXPIRY is enforced by TimestampSigner against the timestamp it embedded
      itself at signing time. That is the tamper-proof one — a caller cannot
      backdate it, which is why `max_age` is injectable rather than the
      timestamp being taken from the payload.
    - COMPLETION SPEED is measured against `iat` in the payload, which only
      ever makes the check stricter and is harmless if forged.
    """
    if not token:
        raise SubmissionTokenError("Missing submission token.")

    try:
        payload = signing.loads(token, salt=SALT, max_age=max_age)
    except signing.SignatureExpired as exc:
        raise SubmissionTokenError("Submission token has expired.") from exc
    except signing.BadSignature as exc:
        raise SubmissionTokenError("Invalid submission token.") from exc

    try:
        elapsed = now.timestamp() - float(payload["iat"])
    except (KeyError, TypeError, ValueError) as exc:
        raise SubmissionTokenError("Malformed submission token.") from exc

    if elapsed < min_seconds:
        raise SubmissionTokenError("Submission completed too quickly.")

    return elapsed
