"""Shared model helpers."""
from django.core.exceptions import ValidationError
from django.conf import settings
from django.db import models


def money_field(verbose_name, **kwargs):
    """Monetary column.

    HELSIN stores every amount in TOMAN as an exact whole number.  A DecimalField (not float,
    not a bare integer) is used so arithmetic is exact and the column type documents intent.
    """
    return models.DecimalField(verbose_name, max_digits=14, decimal_places=0, **kwargs)


def validate_image_size(file):
    limit = getattr(settings, 'MAX_UPLOAD_IMAGE_BYTES', 2 * 1024 * 1024)
    if file.size > limit:
        raise ValidationError(f'حجم تصویر نباید بیشتر از {limit // (1024 * 1024)} مگابایت باشد.')
