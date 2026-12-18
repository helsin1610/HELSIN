"""Upload-time image optimisation (Pillow): EXIF rotation applied, metadata stripped, longest side capped, WebP output.

Applied to newly uploaded product / brand / gallery images only; the bundled SVG sample artwork is untouched.
"""
import logging
from io import BytesIO
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageOps

logger = logging.getLogger('helsin.store')
MAX_SIDE = 1200
QUALITY = 82


def optimize_upload(uploaded, max_side=MAX_SIDE, quality=QUALITY):
    """Return a new ``SimpleUploadedFile`` (WebP) or the original file when it cannot be processed."""
    try:
        uploaded.seek(0)
        with Image.open(uploaded) as source:
            image = ImageOps.exif_transpose(source)            # honour camera rotation, then drop all metadata on save
            image.thumbnail((max_side, max_side))              # never upscales
            if image.mode not in ('RGB', 'RGBA'):
                image = image.convert('RGBA' if 'A' in image.getbands() else 'RGB')
            buffer = BytesIO()
            image.save(buffer, format='WEBP', quality=quality, method=4)
    except Exception:                                          # corrupt / unsupported file: keep the validated original
        logger.warning('image optimisation skipped for %s', getattr(uploaded, 'name', '?'))
        return uploaded
    return SimpleUploadedFile(Path(uploaded.name).stem + '.webp', buffer.getvalue(), content_type='image/webp')


def optimize_field(instance, field_name):
    """Optimise ``instance.<field_name>`` in place if it holds a not-yet-saved upload."""
    field_file = getattr(instance, field_name)
    if field_file and not getattr(field_file, '_committed', True):
        setattr(instance, field_name, optimize_upload(field_file.file))
