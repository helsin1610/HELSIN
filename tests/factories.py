"""Small test-data helpers shared by all test modules."""
import itertools
from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from products.models import Brand, Category, Coupon, Product

_counter = itertools.count(1)


def clear_seed_catalog():
    """Migration 0002 seeds the demo catalog into every database (including the test one); tests that count
    catalog rows start from an empty catalog."""
    Product.objects.all().delete()
    Category.objects.all().delete()
    Brand.objects.all().delete()


def make_category(name='مراقبت پوست', slug=None):
    n = next(_counter)
    return Category.objects.get_or_create(slug=slug or f'cat-{n}', defaults={'name': name})[0]


def make_brand(name=None, slug=None, **kwargs):
    n = next(_counter)
    return Brand.objects.create(name=name or f'برند {n}', slug=slug or f'brand-{n}', **kwargs)


def make_product(price=100000, stock=10, **kwargs):
    n = next(_counter)
    category = kwargs.pop('category', None) or make_category()
    defaults = dict(name=f'محصول {n}', slug=f'product-{n}', category=category, description='توضیح محصول آزمایشی',
                    price=price, stock=stock, is_available=True)
    defaults.update(kwargs)
    return Product.objects.create(**defaults)


def make_user(username=None, staff=False, password='Test-pass-12345'):
    n = next(_counter)
    return User.objects.create_user(username=username or f'user{n}', password=password, is_staff=staff, is_superuser=staff)


def make_coupon(code='SAVE10', **kwargs):
    defaults = dict(code=code, discount_type=Coupon.PERCENT, value=10, min_order_amount=0, per_user_limit=1,
                    is_active=True)
    defaults.update(kwargs)
    return Coupon.objects.create(**defaults)


def past(**delta):
    return timezone.now() - timedelta(**delta)


def future(**delta):
    return timezone.now() + timedelta(**delta)


SHIPPING_FORM = {
    'full_name': 'مشتری آزمایشی', 'phone': '09121234567', 'address': 'تهران، خیابان آزمایش، پلاک ۱۰',
    'postal_code': '1234567890',
}
