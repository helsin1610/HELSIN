import shutil
import tempfile
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from products.images import optimize_upload
from products.models import ProductImage
from tests.factories import make_product


def png_bytes(size=(2400, 1200), color=(200, 120, 110), mode='RGB'):
    buffer = BytesIO()
    Image.new(mode, size, color).save(buffer, format='PNG')
    return buffer.getvalue()


class ImageOptimisationTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, True)

    def test_large_upload_is_resized_and_converted_to_webp(self):
        with override_settings(MEDIA_ROOT=self.media):
            product = make_product(image=SimpleUploadedFile('big photo.png', png_bytes(), content_type='image/png'))
            product.refresh_from_db()
            self.assertTrue(product.image.name.endswith('.webp'))
            with Image.open(product.image.path) as saved:
                self.assertEqual(saved.format, 'WEBP')
                self.assertEqual(max(saved.size), 1200)
                self.assertEqual(saved.size, (1200, 600))                     # aspect ratio preserved

    def test_small_images_are_not_upscaled(self):
        result = optimize_upload(SimpleUploadedFile('s.png', png_bytes((300, 400)), content_type='image/png'))
        with Image.open(result) as image:
            self.assertEqual(image.size, (300, 400))

    def test_transparency_is_kept(self):
        result = optimize_upload(SimpleUploadedFile('t.png', png_bytes((50, 50), (10, 20, 30, 128), 'RGBA'), content_type='image/png'))
        with Image.open(result) as image:
            self.assertIn('A', image.getbands())

    def test_corrupt_file_is_left_alone(self):
        broken = SimpleUploadedFile('x.png', b'not an image', content_type='image/png')
        self.assertIs(optimize_upload(broken), broken)

    def test_gallery_images_are_optimised_too(self):
        with override_settings(MEDIA_ROOT=self.media):
            product = make_product()
            gallery = ProductImage.objects.create(product=product, image=SimpleUploadedFile('g.png', png_bytes(), content_type='image/png'))
            self.assertTrue(gallery.image.name.endswith('.webp'))

    def test_existing_images_are_not_reprocessed_on_later_saves(self):
        with override_settings(MEDIA_ROOT=self.media):
            product = make_product(image=SimpleUploadedFile('a.png', png_bytes(), content_type='image/png'))
            name = product.image.name
            product.name = 'تغییر نام'
            product.save()
            self.assertEqual(product.image.name, name)


class ImageValidationTests(TestCase):
    def test_disallowed_extension_and_oversize_are_rejected_by_validators(self):
        product = make_product()
        product.image = SimpleUploadedFile('evil.svg', b'<svg onload=alert(1)/>', content_type='image/svg+xml')
        with self.assertRaises(ValidationError):
            product.full_clean()
        product.image = SimpleUploadedFile('huge.png', b'0' * (2 * 1024 * 1024 + 1), content_type='image/png')
        with self.assertRaises(ValidationError):
            product.full_clean()
