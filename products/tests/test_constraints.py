"""The database itself must refuse invalid data (checked on the real engine)."""
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from products.models import Coupon, InventoryMovement, Order, OrderItem, Payment, Product
from tests.factories import make_coupon, make_product, make_user


class ProductConstraintTests(TestCase):
    def test_price_must_be_positive(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_product(price=0)

    def test_old_price_must_exceed_price(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_product(price=100, old_price=100)
        make_product(price=100, old_price=150)         # valid discount

    def test_stock_cannot_be_negative(self):
        product = make_product(stock=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.filter(pk=product.pk).update(stock=-1)

    def test_sku_is_unique_but_optional(self):
        make_product(sku='A-1')
        make_product()                                   # no SKU
        make_product()                                   # second product without SKU is fine
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_product(sku='A-1')

    def test_search_text_is_maintained_and_normalised(self):
        product = make_product(name='سرم ويتامين ك', description='ضدلک', specifications={'حجم': '۳۰ میلی‌لیتر'})
        self.assertIn('سرم', product.search_text)
        self.assertIn('ویتامین', product.search_text)          # Arabic Yeh normalised
        self.assertIn('30 میلی لیتر', product.search_text)      # digits + ZWNJ normalised

    def test_money_is_stored_as_exact_decimal(self):
        product = make_product(price=685000)
        product.refresh_from_db()
        self.assertEqual(product.price, Decimal('685000'))
        self.assertIsInstance(product.price, Decimal)


class OrderConstraintTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def _order(self, **kwargs):
        defaults = dict(user=self.user, full_name='x', phone='0912', address='addr', subtotal=1000, discount_total=0,
                        shipping_fee=0, total_price=1000)
        defaults.update(kwargs)
        return Order.objects.create(**defaults)

    def test_total_must_equal_subtotal_minus_discount_plus_shipping(self):
        self._order(subtotal=1000, discount_total=100, shipping_fee=50, total_price=950)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._order(subtotal=1000, discount_total=100, shipping_fee=50, total_price=1000)

    def test_discount_cannot_exceed_subtotal(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._order(subtotal=100, discount_total=200, total_price=-100)

    def test_amounts_cannot_be_negative(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._order(subtotal=-1, total_price=-1)

    def test_idempotency_key_unique_per_user(self):
        self._order(idempotency_key='k' * 32)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._order(idempotency_key='k' * 32)
        other = make_user()
        self._order(user=other, idempotency_key='k' * 32)      # another user may reuse the key value

    def test_order_number_unique(self):
        self._order(order_number='HS-260101-AAAAAA')
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._order(order_number='HS-260101-AAAAAA')

    def test_order_item_rules(self):
        order = self._order()
        product = make_product()
        OrderItem.objects.create(order=order, product=product, product_name='p', unit_price=10, quantity=1)
        with self.assertRaises(IntegrityError), transaction.atomic():           # same product twice in one order
            OrderItem.objects.create(order=order, product=product, product_name='p', unit_price=10, quantity=2)
        other = make_product()
        with self.assertRaises(IntegrityError), transaction.atomic():           # zero quantity
            OrderItem.objects.create(order=order, product=other, product_name='p', unit_price=10, quantity=0)

    def test_product_in_order_cannot_be_deleted(self):
        order = self._order()
        product = make_product()
        OrderItem.objects.create(order=order, product=product, product_name='p', unit_price=10, quantity=1)
        from django.db.models import ProtectedError
        with self.assertRaises(ProtectedError):
            product.delete()


class CouponAndPaymentConstraintTests(TestCase):
    def test_usage_cannot_exceed_limit(self):
        coupon = make_coupon(usage_limit=1)
        Coupon.objects.filter(pk=coupon.pk).update(times_used=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Coupon.objects.filter(pk=coupon.pk).update(times_used=2)

    def test_percentage_over_100_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_coupon(code='TOOMUCH', value=150)

    def test_period_must_be_valid(self):
        from tests.factories import future, past
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_coupon(code='BADPERIOD', starts_at=future(days=2), expires_at=future(days=1))
        make_coupon(code='GOODPERIOD', starts_at=past(days=1), expires_at=future(days=1))

    def test_code_is_stored_upper_case(self):
        self.assertEqual(make_coupon(code=' welcome10 ').code, 'WELCOME10')

    def test_only_one_successful_payment_per_order(self):
        user = make_user()
        order = Order.objects.create(user=user, full_name='x', phone='0912', address='a', subtotal=100, total_price=100)
        Payment.objects.create(order=order, provider='sandbox', amount=100, status=Payment.SUCCEEDED)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Payment.objects.create(order=order, provider='sandbox', amount=100, status=Payment.SUCCEEDED)
        Payment.objects.create(order=order, provider='sandbox', amount=100, status=Payment.FAILED)    # failures may repeat

    def test_inventory_movement_cannot_be_zero(self):
        product = make_product()
        with self.assertRaises(IntegrityError), transaction.atomic():
            InventoryMovement.objects.create(product=product, change=0, stock_after=10, reason='adjustment')
