"""Unit tests: price quotes, discounts (strategies), coupons and shipping."""
from decimal import Decimal

from django.test import SimpleTestCase, TestCase

from products.models import Coupon, CouponRedemption, Order
from products.services.coupons import CouponService, FixedAmountDiscount, PercentageDiscount, compute_discount
from products.services.errors import CouponError, OrderError
from products.services.pricing import PricingService
from products.services.shipping import FlatRateShipping, ShippingRegistry, default_registry
from tests.factories import future, make_coupon, make_product, make_user, past


class ShippingTests(SimpleTestCase):
    def test_flat_rate_and_free_threshold(self):
        method = FlatRateShipping('std', 'Standard', Decimal(60000), Decimal(2000000))
        self.assertEqual(method.quote(Decimal(1999999)), 60000)
        self.assertEqual(method.quote(Decimal(2000000)), 0)

    def test_no_free_threshold(self):
        method = FlatRateShipping('exp', 'Express', Decimal(120000), None)
        self.assertEqual(method.quote(Decimal(99999999)), 120000)

    def test_registry_is_open_for_extension(self):
        registry = default_registry()
        self.assertEqual({m.code for m in registry.all()}, {'standard', 'express'})
        registry.register(FlatRateShipping('pickup', 'Pickup', Decimal(0)))         # new method, no existing code touched
        self.assertEqual(registry.get('pickup').quote(Decimal(1)), 0)

    def test_unknown_method_rejected(self):
        with self.assertRaises(OrderError):
            ShippingRegistry().get('teleport')


class DiscountStrategyTests(SimpleTestCase):
    class _Coupon:
        def __init__(self, kind, value, cap=None):
            self.discount_type, self.value, self.max_discount_amount = kind, Decimal(value), cap

    def test_percentage_rounds_down_to_whole_toman(self):
        self.assertEqual(PercentageDiscount().amount(self._Coupon('percent', 15), Decimal(100001)), Decimal(15000))

    def test_fixed_amount(self):
        self.assertEqual(FixedAmountDiscount().amount(self._Coupon('fixed', 50000), Decimal(1)), 50000)

    def test_compute_discount_caps(self):
        self.assertEqual(compute_discount(self._Coupon('percent', 50, Decimal(30000)), Decimal(200000)), 30000)     # max cap
        self.assertEqual(compute_discount(self._Coupon('fixed', 500000), Decimal(100000)), 100000)                   # never above subtotal
        self.assertEqual(compute_discount(self._Coupon('percent', 10), Decimal(0)), 0)

    def test_new_strategy_can_be_injected(self):
        class Flat100:
            def amount(self, coupon, subtotal):
                return Decimal(100)
        self.assertEqual(compute_discount(self._Coupon('percent', 99), Decimal(1000), {'percent': Flat100()}), 100)


class CouponValidationTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.service = CouponService()

    def test_valid_percentage_coupon(self):
        make_coupon('SAVE10', value=10)
        result = self.service.validate('save10', self.user, Decimal(1000000))
        self.assertEqual(result.discount, 100000)

    def test_unknown_inactive_expired_future_rejected(self):
        make_coupon('OFF', is_active=False)
        make_coupon('OLD', expires_at=past(days=1))
        make_coupon('SOON', starts_at=future(days=1))
        for code, fragment in (('NOPE', 'معتبر نیست'), ('OFF', 'معتبر نیست'), ('OLD', 'پایان'), ('SOON', 'شروع')):
            with self.subTest(code=code), self.assertRaises(CouponError) as ctx:
                self.service.validate(code, self.user, Decimal(1000000))
            self.assertIn(fragment, str(ctx.exception))

    def test_minimum_order_amount(self):
        make_coupon('BIG', min_order_amount=500000)
        with self.assertRaises(CouponError):
            self.service.validate('BIG', self.user, Decimal(499999))
        self.assertGreater(self.service.validate('BIG', self.user, Decimal(500000)).discount, 0)

    def test_anonymous_user_rejected(self):
        from django.contrib.auth.models import AnonymousUser
        make_coupon('ANY')
        with self.assertRaises(CouponError):
            self.service.validate('ANY', AnonymousUser(), Decimal(1000))

    def test_total_usage_limit(self):
        coupon = make_coupon('ONCE', usage_limit=1)
        Coupon.objects.filter(pk=coupon.pk).update(times_used=1)
        with self.assertRaises(CouponError) as ctx:
            self.service.validate('ONCE', self.user, Decimal(1000000))
        self.assertIn('ظرفیت', str(ctx.exception))

    def test_per_user_limit_counts_only_active_redemptions(self):
        coupon = make_coupon('PERUSER', per_user_limit=1)
        order = Order.objects.create(user=self.user, full_name='x', phone='0912', address='a', subtotal=100, total_price=100)
        redemption = CouponRedemption.objects.create(coupon=coupon, user=self.user, order=order, amount=10)
        with self.assertRaises(CouponError):
            self.service.validate('PERUSER', self.user, Decimal(1000000))
        from django.utils import timezone
        redemption.released_at = timezone.now()                 # order cancelled -> usage given back
        redemption.save()
        self.assertGreater(self.service.validate('PERUSER', self.user, Decimal(1000000)).discount, 0)

    def test_coupon_giving_no_discount_is_rejected(self):
        make_coupon('ZERO', discount_type='fixed', value=1)
        make_coupon('CAPPED', value=50, max_discount_amount=0)
        with self.assertRaises(CouponError):
            self.service.validate('CAPPED', self.user, Decimal(100000))


class PricingServiceTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.pricing = PricingService()
        self.a = make_product(price=300000)
        self.b = make_product(price=150000)

    def test_subtotal_shipping_and_total(self):
        quote = self.pricing.quote([(self.a, 2), (self.b, 1)], self.user)
        self.assertEqual(quote.subtotal, 750000)
        self.assertEqual(quote.discount, 0)
        self.assertEqual(quote.shipping_fee, 60000)              # below the free-shipping threshold
        self.assertEqual(quote.total, 810000)

    def test_free_shipping_applies_on_payable_amount_after_discount(self):
        big = make_product(price=2000000)
        make_coupon('HALF', value=50)
        no_coupon = self.pricing.quote([(big, 1)], self.user)
        self.assertEqual(no_coupon.shipping_fee, 0)              # exactly at the threshold
        with_coupon = self.pricing.quote([(big, 1)], self.user, 'HALF')
        self.assertEqual(with_coupon.discount, 1000000)
        self.assertEqual(with_coupon.shipping_fee, 60000)        # payable amount fell below the threshold
        self.assertEqual(with_coupon.total, 1060000)

    def test_invalid_coupon_is_reported_not_applied(self):
        quote = self.pricing.quote([(self.a, 1)], self.user, 'BOGUS')
        self.assertEqual(quote.discount, 0)
        self.assertIn('معتبر نیست', quote.coupon_error)

    def test_strict_mode_raises(self):
        with self.assertRaises(CouponError):
            self.pricing.quote([(self.a, 1)], self.user, 'BOGUS', strict_coupon=True)

    def test_empty_basket_has_no_shipping(self):
        quote = self.pricing.quote([], self.user)
        self.assertEqual((quote.subtotal, quote.shipping_fee, quote.total), (0, 0, 0))

    def test_unknown_shipping_method_rejected(self):
        with self.assertRaises(OrderError):
            self.pricing.quote([(self.a, 1)], self.user, None, 'rocket')

    def test_express_shipping(self):
        self.assertEqual(self.pricing.quote([(self.a, 1)], self.user, None, 'express').shipping_fee, 120000)
