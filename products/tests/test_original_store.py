"""The ORIGINAL HELSIN test-suite (7 tests), preserved.

Changes relative to the original ``products/tests.py`` (every change is listed in docs/CHANGELOG.md):
* imports changed to absolute (``products.models``) because ``tests.py`` became a ``tests`` package;
* ``test_checkout_creates_order_and_reduces_stock``: the order total now also contains the shipping fee that the
  extended store charges below the free-shipping threshold, so the assertion checks ``subtotal == 250000`` and
  ``total_price == subtotal + shipping_fee`` instead of ``total_price == 250000``.
All other assertions are untouched.
"""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from products.models import Category, Order, OrderItem, Product


class HelsinStoreTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name='مراقبت پوست',
            slug='test-skincare'
        )
        self.product = Product.objects.create(
            name='محصول آزمایشی',
            slug='test-product',
            category=self.category,
            description='توضیح آزمایشی',
            price=125000,
            stock=10,
            is_available=True
        )
        self.user = User.objects.create_user(
            username='customer_test',
            password='Test-pass-12345'
        )

    def test_home_returns_success(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)

    def test_catalog_search(self):
        response = self.client.get(
            reverse('products:catalog'),
            {'q': 'آزمایشی'}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'محصول آزمایشی')

    def test_add_to_cart(self):
        response = self.client.post(
            reverse('products:cart_add', args=[self.product.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.client.session['cart'][str(self.product.pk)],
            1
        )

    def test_checkout_requires_login(self):
        response = self.client.get(reverse('products:checkout'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)

    def test_checkout_creates_order_and_reduces_stock(self):
        self.client.force_login(self.user)
        session = self.client.session
        session['cart'] = {str(self.product.pk): 2}
        session.save()

        response = self.client.post(
            reverse('products:checkout'),
            {
                'full_name': 'کاربر آزمایشی',
                'phone': '09120000000',
                'address': 'نشانی آزمایشی',
                'postal_code': '1234567890',
            }
        )

        self.assertEqual(response.status_code, 302)

        order = Order.objects.get(user=self.user)
        self.product.refresh_from_db()

        self.assertEqual(order.subtotal, 250000)                                   # was: total_price == 250000
        self.assertEqual(order.total_price, order.subtotal + order.shipping_fee)    # shipping is new in the extended store
        self.assertEqual(
            OrderItem.objects.filter(order=order).count(),
            1
        )
        self.assertEqual(self.product.stock, 8)
        self.assertEqual(self.client.session.get('cart'), {})

    def test_order_is_private_to_owner(self):
        other = User.objects.create_user(
            username='other_test',
            password='Test-pass-12345'
        )
        order = Order.objects.create(
            user=other,
            full_name='Other',
            phone='0912',
            address='Address',
            total_price=100,
            subtotal=100,                                                           # required by the new total-consistency constraint
        )
        self.client.force_login(self.user)

        response = self.client.get(
            reverse('products:order_success', args=[order.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_checkout_rejects_quantity_above_stock(self):
        self.product.stock = 1
        self.product.save(update_fields=['stock'])

        self.client.force_login(self.user)
        session = self.client.session
        session['cart'] = {str(self.product.pk): 2}
        session.save()

        response = self.client.post(
            reverse('products:checkout'),
            {
                'full_name': 'کاربر آزمایشی',
                'phone': '09120000000',
                'address': 'نشانی آزمایشی',
                'postal_code': '1234567890',
            }
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Order.objects.filter(user=self.user).exists())

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 1)
