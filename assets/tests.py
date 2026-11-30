"""M1: the media table and the two serializer shapes.

The SVG test is the one that matters. An ImageField validates through Pillow,
which cannot open SVG, so it would reject the studio's own logo — and all
three assets the site ships today are SVG.
"""

import io
import shutil
import tempfile
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIRequestFactory

from assets.models import Asset
from assets.serializers import AssetRefSerializer, AssetSerializer

# The real file the site ships, not a fabricated one.
SHIPPED_LOGO = (
    Path(__file__).resolve().parent.parent.parent
    / "cryptid-films-fe"
    / "public"
    / "logo-placeholder.svg"
)

MEDIA_ROOT = tempfile.mkdtemp(prefix="cryptid-test-media-")


def make_jpeg(width=640, height=400):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (20, 20, 24)).save(buffer, format="JPEG")
    return SimpleUploadedFile(
        "still.jpg", buffer.getvalue(), content_type="image/jpeg"
    )


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class AssetUploadTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def test_the_shipped_svg_logo_uploads(self):
        """The check an ImageField would fail.

        Pillow cannot open SVG, so ImageField's validator rejects it outright
        with "Upload a valid image". This uses the actual file from the
        frontend's public/ directory rather than a synthetic one.
        """
        self.assertTrue(SHIPPED_LOGO.exists(), f"missing fixture: {SHIPPED_LOGO}")

        upload = SimpleUploadedFile(
            "logo-placeholder.svg",
            SHIPPED_LOGO.read_bytes(),
            content_type="image/svg+xml",
        )
        asset = Asset(file=upload, alt="Cryptid Films", width=40, height=40)
        asset.full_clean()
        asset.save()

        self.assertEqual(asset.kind, Asset.Kind.VECTOR)
        self.assertTrue(asset.file.name.endswith(".svg"))

    def test_svg_dimensions_are_left_to_the_editor(self):
        """Pillow cannot measure an SVG, so these must not be invented."""
        upload = SimpleUploadedFile(
            "mark.svg", SHIPPED_LOGO.read_bytes(), content_type="image/svg+xml"
        )
        asset = Asset.objects.create(file=upload, alt="")

        self.assertEqual(asset.kind, Asset.Kind.VECTOR)
        self.assertIsNone(asset.width)
        self.assertIsNone(asset.height)

    def test_raster_dimensions_are_filled_automatically(self):
        asset = Asset.objects.create(file=make_jpeg(640, 400), alt="A still")

        self.assertEqual(asset.kind, Asset.Kind.RASTER)
        self.assertEqual((asset.width, asset.height), (640, 400))

    def test_disallowed_extension_is_rejected(self):
        upload = SimpleUploadedFile(
            "payload.pdf", b"%PDF-1.4 not an image", content_type="application/pdf"
        )
        asset = Asset(file=upload, alt="")

        with self.assertRaises(ValidationError):
            asset.full_clean()

    def test_renamed_extension_is_caught_by_content_type(self):
        """An extension is trivially renamed, so both checks have to agree."""
        upload = SimpleUploadedFile(
            "payload.png", b"%PDF-1.4 not an image", content_type="application/pdf"
        )
        asset = Asset(file=upload, alt="")

        with self.assertRaises(ValidationError):
            asset.full_clean()

    def test_asset_with_neither_file_nor_fallback_is_rejected(self):
        """It would serialize to an empty src, which renders a broken image."""
        with self.assertRaises(ValidationError):
            Asset(alt="").full_clean()


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class AssetSerializerTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.request = APIRequestFactory().get("/api/navigation/")

    def test_src_is_the_fallback_verbatim_when_no_file_is_uploaded(self):
        """This is what keeps M2's contract gate exact on day one."""
        asset = Asset.objects.create(src_fallback="/logo-placeholder.svg", alt="")

        data = AssetSerializer(asset, context={"request": self.request}).data

        self.assertEqual(data["src"], "/logo-placeholder.svg")

    def test_src_is_absolute_when_a_file_is_uploaded(self):
        """The frontend is a different origin, so a relative URL would 404."""
        asset = Asset.objects.create(file=make_jpeg(), alt="")

        data = AssetSerializer(asset, context={"request": self.request}).data

        self.assertTrue(
            data["src"].startswith("http"), f"expected absolute URL, got {data['src']}"
        )

    def test_blank_alt_serializes_as_empty_string_not_null(self):
        """React drops a null alt attribute from the DOM entirely.

        Both shipped featured images carry alt: '' deliberately — they are
        decorative and the adjacent text already names them.
        """
        asset = Asset.objects.create(src_fallback="/placeholder-poster.svg", alt="")

        data = AssetSerializer(asset, context={"request": self.request}).data

        self.assertEqual(data["alt"], "")
        self.assertIsNotNone(data["alt"])

    def test_full_serializer_emits_exactly_four_keys(self):
        asset = Asset.objects.create(src_fallback="/logo-placeholder.svg", alt="")

        data = AssetSerializer(asset, context={"request": self.request}).data

        self.assertEqual(set(data), {"src", "alt", "width", "height"})

    def test_ref_serializer_emits_exactly_two_keys(self):
        """navigation.js:110-113 carries exactly {src, alt}.

        MegaPanel.jsx hardcodes the dimensions, so emitting them here
        would add keys the component never reads — and M2 compares payloads by
        equality. This assertion is what makes featured.image structurally
        correct rather than a documented exception to the gate.
        """
        asset = Asset.objects.create(
            src_fallback="/placeholder-poster.svg", alt="", width=400, height=600
        )

        data = AssetRefSerializer(asset, context={"request": self.request}).data

        self.assertEqual(set(data), {"src", "alt"})

    def test_serializer_without_request_falls_back_to_a_relative_url(self):
        """Instantiating a serializer directly must not raise."""
        asset = Asset.objects.create(file=make_jpeg(), alt="")

        data = AssetSerializer(asset).data

        self.assertTrue(data["src"].startswith("/"))
