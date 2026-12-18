"""Idempotent demonstration data: verified brand records, sample specifications and sample coupons.

Run with ``python manage.py seed_demo_data``.  Safe to run repeatedly; it never deletes anything and never touches
prices, stock or orders.  Everything it creates is labelled as sample / demonstration data.

Brand policy (see docs/CATALOG_DATA.md): a brand is added only when independent sources show it is a real Iranian
brand.  No product, price, stock level, specification or image of a real brand is invented: real-brand products
must be entered by the store owner from the manufacturer's own information.
"""
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from products.models import Brand, Coupon, Product

# name, name_en, slug, description, data_source -- every source is a public page found while preparing the project.
VERIFIED_BRANDS = [
    ('سینره', 'Cinere', 'cinere',
     'برند ایرانی مراقبت از پوست و مو، محصول شرکت طبیعت زنده (تأسیس ۱۳۷۶).',
     'اطلاعات برند از گزارش Financial Tribune و صفحهٔ مثبت سبز (mosbatesabz.com/mag/cinere-iran-cosmetica) بررسی شد؛ فهرست محصولات بررسی نشده است.'),
    ('سریتا', 'Serita (Cerita)', 'serita',
     'برند ایرانی مراقبت پوست و مو (شرکت پارس آزمای طب بنا بر فروشگاه‌های اینترنتی).',
     'منبع: صفحهٔ برند در mosbatesabz.com و فروشگاه‌های اینترنتی؛ وب‌سایت رسمی پیدا نشد، بنابراین اطلاعات باید از سازنده تأیید شود.'),
    ('مای', 'MY', 'my-cosmetics',
     'برند ایرانی لوازم آرایشی و بهداشتی متعلق به شرکت ACT Cosmetics.',
     'منبع: گزارش cosmeticsbusiness.com دربارهٔ بازار لوازم آرایشی ایران (حدود ۱۳۹۶)؛ اطلاعات جاری محصولات بررسی نشده است.'),
]

# Specifications that are stated by the project's OWN sample artwork / descriptions (volume labels on the SVG
# bottles, colour words in the sample descriptions).  Nothing here describes a real-world product.
SAMPLE_SPECS = {
    'glow-serum': {'حجم': '30 میلی‌لیتر', 'نوع محصول': 'سرم'},
    'daily-cream': {'حجم': '50 میلی‌لیتر', 'نوع محصول': 'کرم روز'},
    'soft-cleanser': {'حجم': '150 میلی‌لیتر', 'نوع محصول': 'شوینده صورت'},
    'rose-mist': {'حجم': '100 میلی‌لیتر', 'نوع محصول': 'میست'},
    'daily-spf50': {'SPF': '50', 'حجم': '50 میلی‌لیتر', 'نوع محصول': 'ضدآفتاب'},
    'velvet-lip-rose': {'رنگ': 'رز ملایم', 'نوع محصول': 'رژ لب'},
    'soft-blush-peony': {'رنگ': 'صورتی گرم', 'نوع محصول': 'رژگونه'},
    'golden-care-oil': {'نوع محصول': 'روغن مراقبتی بدن'},
}


class Command(BaseCommand):
    help = 'Create verified brand records, sample specifications and sample coupons (idempotent).'

    def handle(self, *args, **options):
        for name, name_en, slug, description, source in VERIFIED_BRANDS:
            brand, created = Brand.objects.update_or_create(
                slug=slug, defaults={'name': name, 'name_en': name_en, 'country': 'ایران',
                                     'description': description, 'data_source': source, 'is_active': True})
            self.stdout.write(f'brand {"created" if created else "updated"}: {brand.name}')

        for slug, specs in SAMPLE_SPECS.items():
            product = Product.objects.filter(slug=slug).first()
            if product is None:
                continue
            if not product.specifications:
                product.specifications = specs
                product.save()
                self.stdout.write(f'specifications added: {slug}')

        now = timezone.now()
        coupons = [
            dict(code='WELCOME10', description='نمونه آزمایشی: ۱۰٪ تخفیف، حداکثر ۱۰۰ هزار تومان', discount_type=Coupon.PERCENT,
                 value=Decimal(10), min_order_amount=Decimal(300000), max_discount_amount=Decimal(100000),
                 usage_limit=100, per_user_limit=1),
            dict(code='HELSIN50K', description='نمونه آزمایشی: ۵۰ هزار تومان تخفیف برای سفارش بالای ۵۰۰ هزار تومان',
                 discount_type=Coupon.FIXED, value=Decimal(50000), min_order_amount=Decimal(500000),
                 usage_limit=50, per_user_limit=1),
        ]
        for data in coupons:
            code = data.pop('code')
            _, created = Coupon.objects.get_or_create(code=code, defaults={**data, 'starts_at': now,
                                                                            'expires_at': now + timedelta(days=365), 'is_active': True})
            self.stdout.write(f'coupon {"created" if created else "exists"}: {code}')
        self.stdout.write(self.style.SUCCESS('Demo data ready (all of it is sample data).'))
