"""One media table behind every image the API emits.

`FileField`, not `ImageField`. ImageField validates uploads through Pillow,
which cannot open SVG — and all three assets the site ships today are SVG
(public/logo-placeholder.svg, placeholder-poster.svg, favicon.svg). An
ImageField would reject the studio's own logo with "Upload a valid image".

The cost of that choice is that FileField ships no validation at all, so the
extension and content-type check below is explicit rather than inherited.
"""

from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models

from core.models import TimeStampedModel

ALLOWED_EXTENSIONS = ["svg", "png", "jpg", "jpeg", "webp", "avif"]

# Checked in addition to the extension, since an extension is trivially
# renamed. Both have to agree.
ALLOWED_CONTENT_TYPES = {
    "image/svg+xml",
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/avif",
}

RASTER_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "avif"}


def validate_content_type(file):
    """Reject a file whose reported content type is not an allowed image.

    FileExtensionValidator covers the name; this covers what the browser said
    the bytes are. Neither is proof on its own.
    """
    content_type = getattr(file.file, "content_type", None)
    if content_type is None:
        # Already-stored files have no content_type on re-save. The extension
        # validator still applies, so this is not a hole.
        return
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise ValidationError(
            "%(value)s is not an allowed image type.",
            params={"value": content_type},
        )


class Asset(TimeStampedModel):
    class Kind(models.TextChoices):
        RASTER = "raster", "Raster (PNG, JPEG, WebP, AVIF)"
        VECTOR = "vector", "Vector (SVG)"

    file = models.FileField(
        upload_to="assets/%Y/%m/",
        null=True,
        blank=True,
        validators=[
            FileExtensionValidator(allowed_extensions=ALLOWED_EXTENSIONS),
            validate_content_type,
        ],
        help_text="Leave empty if the file is still served from the frontend's public/ directory.",
    )

    src_fallback = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text=(
            "Literal path the frontend already serves, e.g. /logo-placeholder.svg. "
            "Used verbatim when no file is uploaded, so the API returns the same "
            "string the site ships today."
        ),
    )

    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.RASTER)

    # NOT NULL, blank allowed. React drops a null alt attribute from the DOM
    # entirely, and both shipped featured images carry alt: '' deliberately —
    # they are decorative and the adjacent text already names them.
    alt = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Leave empty for decorative images. Never null: an empty alt is meaningful.",
    )

    # Passed straight to <img width height> by Header.jsx, so they are part of
    # the payload rather than metadata. Auto-filled for rasters; an editor must
    # type them for vectors, because Pillow cannot measure an SVG.
    width = models.PositiveSmallIntegerField(null=True, blank=True)
    height = models.PositiveSmallIntegerField(null=True, blank=True)

    title = models.CharField(max_length=255, blank=True, default="")
    credit = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.title or self.src_fallback or f"Asset {self.pk}"

    def clean(self):
        if not self.file and not self.src_fallback:
            raise ValidationError(
                "Provide either an uploaded file or a fallback path — "
                "an asset with neither serializes to an empty src."
            )

    @property
    def extension(self):
        name = self.file.name if self.file else self.src_fallback
        return name.rsplit(".", 1)[-1].lower() if "." in (name or "") else ""

    def save(self, *args, **kwargs):
        extension = self.extension
        if extension:
            self.kind = self.Kind.VECTOR if extension == "svg" else self.Kind.RASTER

        # Measure rasters once, on upload. An SVG has no intrinsic pixel size
        # Pillow can read, so those stay whatever the editor typed.
        if self.file and self.kind == self.Kind.RASTER:
            self._fill_dimensions()

        super().save(*args, **kwargs)

    def _fill_dimensions(self):
        """Measure from a copy of the bytes, never from the file itself.

        Reading through Pillow directly — and especially closing afterwards —
        leaves the upload closed and seeked to the end, and FileField.save()
        then fails with "I/O operation on closed file" before anything reaches
        storage. Copying the bytes keeps the upload intact and rewound for the
        write that follows.
        """
        import io

        from PIL import Image, UnidentifiedImageError

        try:
            handle = self.file
            if handle.closed:
                handle.open("rb")
            handle.seek(0)
            data = handle.read()
            handle.seek(0)

            with Image.open(io.BytesIO(data)) as image:
                self.width, self.height = image.size
        except (UnidentifiedImageError, OSError, ValueError):
            # A file Pillow cannot read is not fatal here — the validators
            # already ran, and a missing dimension is recoverable by hand.
            pass
