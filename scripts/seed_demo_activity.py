"""Populate a DEMO database with sample users, orders, reviews and favorites (for the live demo, screenshots and UI tests).

Never run this against your real database.  Use scripts/reset_demo_db.ps1 (it sets HELSIN_DB_NAME=helsin_demo for you), or:

    $env:HELSIN_DB_NAME = "helsin_demo"
    python manage.py shell -c "exec(open('scripts/seed_demo_activity.py', encoding='utf-8').read())"

Demo passwords are generated randomly and written to ``demo_accounts.json`` in the project root (git-ignored); they are not printed.
"""
import json
import random
import secrets
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone

from engagement.models import Favorite, Review
from engagement.services import ReviewService
from products.models import Order, Product
from products.services import ShippingDetails, build_order_service, build_payment_service

if 'demo' not in settings.DATABASES['default'].get('NAME', ''):
    raise SystemExit('Refusing to seed: the active database name does not contain "demo". Set HELSIN_DB_NAME=helsin_demo first.')

random.seed(7)
call_command('seed_demo_data', verbosity=0)

accounts = {}
for username, staff in (('demo_customer', False), ('demo_staff', True), ('sara_t', False), ('ali_k', False), ('mina_r', False)):
    password = secrets.token_urlsafe(14)
    user, _ = User.objects.get_or_create(username=username, defaults={'email': f'{username}@example.com'})
    user.set_password(password)
    user.is_staff = user.is_superuser = staff
    user.save()
    accounts[username] = password
Path(settings.BASE_DIR / 'demo_accounts.json').write_text(json.dumps(accounts), encoding='utf-8')

staff = User.objects.get(username='demo_staff')
service, payments = build_order_service(), build_payment_service()
products = list(Product.objects.filter(is_available=True).order_by('pk'))
details = ShippingDetails(full_name='مشتری نمونه', phone='09121234567', address='تهران، خیابان نمونه، پلاک ۱۰',
                          postal_code='1234567890', city='تهران', province='تهران')

if not Order.objects.filter(user__username__in=['sara_t', 'ali_k', 'mina_r']).exists():
    made = []
    for i, username in enumerate(['sara_t', 'ali_k', 'mina_r', 'sara_t', 'ali_k', 'mina_r', 'sara_t', 'ali_k']):
        user = User.objects.get(username=username)
        lines = [(p.pk, random.randint(1, 2)) for p in random.sample(products, k=random.randint(1, 3))]
        try:
            order = service.place_order(user, lines, details, shipping_code='standard' if i % 3 else 'express').order
        except Exception as error:                      # stock ran low: skip this one
            print('skip:', error)
            continue
        made.append(order)
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(days=random.randint(0, 9), hours=random.randint(0, 10)))
    for index, order in enumerate(made):
        if index % 2 == 0:
            payment = payments.start(order.pk, order.user)
            payments.complete(payment.public_id, {'outcome': 'success', 'signature': payments.provider.sign(payment, 'success')})
        if index in (0, 1):
            service.change_status(order.pk, 'processing', staff)
        if index == 0:
            service.change_status(order.pk, 'sent', staff)
            service.change_status(order.pk, 'completed', staff)
        if index == 5:
            service.cancel(order.pk, staff, by_staff=True)

reviews = [
    ('sara_t', 'glow-serum', 5, 'بافت سبک و جذب سریع', 'این سرم برای روتین روزانه‌ام عالی بود، بافتش سبک است و زود جذب می‌شود.'),
    ('ali_k', 'glow-serum', 4, 'خوب بود', 'بسته‌بندی مرتب و ارسال سریع بود. برای پوست من مناسب بود.'),
    ('mina_r', 'daily-spf50', 5, 'ضدآفتاب روزانه', 'روی پوست چرب هم سنگین نبود و برای استفاده روزانه راحت است.'),
    ('sara_t', 'velvet-lip-rose', 4, 'رنگ ملایم', 'رنگ طبیعی و ملایمی دارد و برای آرایش روزانه مناسب است.'),
]
for username, slug, rating, title, body in reviews:
    user, product = User.objects.get(username=username), Product.objects.get(slug=slug)
    if not Review.objects.filter(user=user, product=product).exists():
        review = ReviewService().submit(user, product, rating, title, body)
        ReviewService().moderate(review, Review.APPROVED, staff)
Favorite.objects.get_or_create(user=User.objects.get(username='demo_customer'), product=Product.objects.get(slug='rose-mist'))
print('demo data ready: users=%d orders=%d reviews=%d  (passwords: demo_accounts.json)' % (User.objects.count(), Order.objects.count(), Review.objects.count()))
