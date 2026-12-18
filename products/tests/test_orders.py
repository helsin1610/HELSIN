"""Integration tests: placing, pricing, cancelling and paying for orders (real PostgreSQL transactions)."""
from django.test import TestCase

from products.models import CouponRedemption, InventoryMovement, Order, Payment
from products.services import ShippingDetails, build_order_service, build_payment_service
from products.services.errors import CouponError, InsufficientStock, OrderError, PaymentError
from products.services.inventory import InventoryService
from products.services.orders import ALLOWED_TRANSITIONS
from tests.factories import make_coupon, make_product, make_user

DETAILS = ShippingDetails(full_name='مشتری', phone='09121234567', address='تهران، خیابان آزمایش ۱۰', postal_code='1234567890')


class PlaceOrderTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.service = build_order_service()
        self.a = make_product(price=300000, stock=5, sku='SKU-A')
        self.b = make_product(price=150000, stock=2)

    def place(self, lines=None, **kwargs):
        lines = [(self.a.pk, 2), (self.b.pk, 1)] if lines is None else lines
        return self.service.place_order(self.user, lines, DETAILS, **kwargs)

    def test_creates_order_items_snapshot_history_and_ledger(self):
        placed = self.place(idempotency_key='a' * 32)
        order = placed.order
        self.assertTrue(placed.created)
        self.assertEqual((order.subtotal, order.discount_total, order.shipping_fee, order.total_price), (750000, 0, 60000, 810000))
        self.assertRegex(order.order_number, r'^HS-\d{6}-[A-Z2-9]{6}$')
        self.assertEqual(order.status, 'pending')
        self.assertEqual(order.payment_status, 'unpaid')
        items = {i.product_id: i for i in order.items.all()}
        self.assertEqual(items[self.a.pk].unit_price, 300000)
        self.assertEqual(items[self.a.pk].product_name, self.a.name)           # historical snapshot
        self.assertEqual(items[self.a.pk].sku, 'SKU-A')
        self.assertEqual(order.status_history.get().to_status, 'pending')
        movements = InventoryMovement.objects.filter(order=order)
        self.assertEqual(sorted(m.change for m in movements), [-2, -1])
        self.a.refresh_from_db(), self.b.refresh_from_db()
        self.assertEqual((self.a.stock, self.b.stock), (3, 1))

    def test_snapshot_survives_later_catalog_changes(self):
        original_name = self.a.name
        order = self.place().order
        self.a.name, self.a.price = 'نام جدید', 999999
        self.a.save()
        item = order.items.get(product=self.a)
        self.assertEqual((item.product_name, item.unit_price), (original_name, 300000))

    def test_duplicate_lines_are_merged(self):
        order = self.place([(self.a.pk, 1), (self.a.pk, 2)]).order
        self.assertEqual(order.items.get().quantity, 3)

    def test_empty_basket_and_bad_quantities_rejected(self):
        for lines in ([], [(self.a.pk, 0)], [(self.a.pk, -1)], [(self.a.pk, 1000)]):
            with self.subTest(lines=lines), self.assertRaises(OrderError):
                self.place(lines)
        self.assertEqual(Order.objects.count(), 0)

    def test_overselling_is_rejected_and_nothing_is_written(self):
        with self.assertRaises(InsufficientStock):
            self.place([(self.a.pk, 1), (self.b.pk, 3)])              # b has only 2
        self.assertEqual(Order.objects.count(), 0)
        self.a.refresh_from_db()
        self.assertEqual(self.a.stock, 5)                              # a's deduction rolled back / never happened
        self.assertEqual(InventoryMovement.objects.count(), 0)

    def test_inactive_or_missing_product_rejected(self):
        self.b.is_available = False
        self.b.save()
        with self.assertRaises(OrderError):
            self.place()
        with self.assertRaises(OrderError):
            self.place([(999999, 1)])

    def test_expected_total_mismatch_is_rejected(self):
        with self.assertRaises(OrderError) as ctx:
            self.place(expected_total=1)                               # browser claims a manipulated total
        self.assertIn('تغییر', str(ctx.exception))
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.place(expected_total=810000).order.total_price, 810000)

    def test_unknown_shipping_method_rejected(self):
        with self.assertRaises(OrderError):
            self.place(shipping_code='rocket')

    def test_idempotent_replay_returns_same_order_without_second_deduction(self):
        first = self.place(idempotency_key='b' * 32)
        second = self.place(idempotency_key='b' * 32)
        self.assertFalse(second.created)
        self.assertEqual(first.order.pk, second.order.pk)
        self.assertEqual(Order.objects.count(), 1)
        self.a.refresh_from_db()
        self.assertEqual(self.a.stock, 3)                              # deducted once

    def test_coupon_discount_recorded_and_redeemed(self):
        coupon = make_coupon('SAVE20', value=20, usage_limit=5)
        order = self.place(coupon_code='save20').order
        self.assertEqual(order.discount_total, 150000)
        self.assertEqual(order.total_price, 750000 - 150000 + 60000)
        self.assertEqual(order.coupon_id, coupon.pk)
        self.assertEqual(order.coupon_code, 'SAVE20')
        coupon.refresh_from_db()
        self.assertEqual(coupon.times_used, 1)
        self.assertEqual(CouponRedemption.objects.get(order=order).amount, 150000)

    def test_invalid_coupon_aborts_the_order(self):
        with self.assertRaises(CouponError):
            self.place(coupon_code='BOGUS')
        self.assertEqual(Order.objects.count(), 0)
        self.a.refresh_from_db()
        self.assertEqual(self.a.stock, 5)

    def test_per_user_coupon_limit_blocks_second_use(self):
        make_coupon('ONEUSE', per_user_limit=1)
        self.place(coupon_code='ONEUSE')
        with self.assertRaises(CouponError):
            self.place([(self.a.pk, 1)], coupon_code='ONEUSE')

    def test_total_coupon_limit_blocks_other_users(self):
        make_coupon('LAST', usage_limit=1, per_user_limit=5)
        self.place(coupon_code='LAST')
        other = make_user()
        with self.assertRaises(CouponError):
            self.service.place_order(other, [(self.a.pk, 1)], DETAILS, coupon_code='LAST')


class CancelTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.staff = make_user(staff=True)
        self.service = build_order_service()
        self.product = make_product(price=100000, stock=5)

    def order(self, qty=2, **kwargs):
        return self.service.place_order(self.user, [(self.product.pk, qty)], DETAILS, **kwargs).order

    def test_customer_cancel_restores_stock_and_releases_coupon(self):
        coupon = make_coupon('CXL', per_user_limit=1)
        order = self.order(coupon_code='CXL')
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)
        self.service.cancel(order.pk, self.user)
        order.refresh_from_db(), self.product.refresh_from_db(), coupon.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertIsNotNone(order.cancelled_at)
        self.assertEqual(self.product.stock, 5)
        self.assertEqual(coupon.times_used, 0)
        self.assertIsNotNone(CouponRedemption.objects.get(order=order).released_at)
        self.assertEqual(list(order.status_history.values_list('to_status', flat=True)), ['pending', 'cancelled'])
        self.assertEqual(InventoryMovement.objects.filter(order=order, reason='cancellation').get().change, 2)
        make_coupon_use = self.service.place_order(self.user, [(self.product.pk, 1)], DETAILS, coupon_code='CXL')
        self.assertEqual(make_coupon_use.order.coupon_id, coupon.pk)         # usage was given back

    def test_cancel_is_idempotent_no_double_restock(self):
        order = self.order()
        self.service.cancel(order.pk, self.user)
        self.service.cancel(order.pk, self.user)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    def test_other_user_cannot_cancel(self):
        order = self.order()
        with self.assertRaises(OrderError):
            self.service.cancel(order.pk, make_user())
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')

    def test_customer_cannot_cancel_after_processing_but_staff_can(self):
        order = self.order()
        self.service.change_status(order.pk, 'processing', self.staff)
        with self.assertRaises(OrderError):
            self.service.cancel(order.pk, self.user)
        self.service.change_status(order.pk, 'cancelled', self.staff)
        order.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')

    def test_sent_order_cannot_be_cancelled(self):
        order = self.order()
        for status in ('processing', 'sent'):
            self.service.change_status(order.pk, status, self.staff)
        with self.assertRaises(OrderError):
            self.service.change_status(order.pk, 'cancelled', self.staff)

    def test_non_staff_cannot_use_staff_cancel(self):
        order = self.order()
        with self.assertRaises(OrderError):
            self.service.cancel(order.pk, self.user, by_staff=True)


class StatusTransitionTests(TestCase):
    def setUp(self):
        self.staff = make_user(staff=True)
        self.service = build_order_service()
        product = make_product(stock=5)
        self.order = self.service.place_order(make_user(), [(product.pk, 1)], DETAILS).order

    def test_valid_path_and_history(self):
        for status in ('processing', 'sent', 'completed'):
            self.service.change_status(self.order.pk, status, self.staff, 'ok')
        self.assertEqual(list(self.order.status_history.values_list('to_status', flat=True)),
                         ['pending', 'processing', 'sent', 'completed'])

    def test_invalid_jumps_rejected(self):
        for target in ('sent', 'completed'):
            with self.subTest(target=target), self.assertRaises(OrderError):
                self.service.change_status(self.order.pk, target, self.staff)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'pending')

    def test_terminal_states_have_no_exits(self):
        self.assertEqual(ALLOWED_TRANSITIONS['completed'], set())
        self.assertEqual(ALLOWED_TRANSITIONS['cancelled'], set())


class PaymentTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.order_service = build_order_service()
        self.payments = build_payment_service()
        product = make_product(price=100000, stock=5)
        self.order = self.order_service.place_order(self.user, [(product.pk, 1)], DETAILS).order

    def _signed(self, payment, outcome):
        return {'outcome': outcome, 'signature': self.payments.provider.sign(payment, outcome)}

    def test_successful_sandbox_payment_marks_order_paid(self):
        payment = self.payments.start(self.order.pk, self.user)
        self.assertTrue(payment.is_sandbox)
        self.assertEqual(payment.amount, self.order.total_price)
        done = self.payments.complete(payment.public_id, self._signed(payment, 'success'))
        self.order.refresh_from_db()
        self.assertEqual((done.status, self.order.payment_status), ('succeeded', 'paid'))
        self.assertTrue(done.reference.startswith('SBX-'))

    def test_forged_or_missing_signature_never_marks_paid(self):
        payment = self.payments.start(self.order.pk, self.user)
        for payload in ({'outcome': 'success', 'signature': 'deadbeef'}, {'outcome': 'success'}, {},
                        {'outcome': 'success', 'signature': self.payments.provider.sign(payment, 'failure')}):
            with self.subTest(payload=payload):
                result = self.payments.complete(payment.public_id, payload)
                self.assertNotEqual(result.status, 'succeeded')
        self.order.refresh_from_db()
        self.assertNotEqual(self.order.payment_status, 'paid')

    def test_failed_payment_can_be_retried(self):
        payment = self.payments.start(self.order.pk, self.user)
        self.payments.complete(payment.public_id, self._signed(payment, 'failure'))
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'failed')
        retry = self.payments.start(self.order.pk, self.user)
        self.assertNotEqual(retry.pk, payment.pk)

    def test_duplicate_callback_is_idempotent(self):
        payment = self.payments.start(self.order.pk, self.user)
        payload = self._signed(payment, 'success')
        first = self.payments.complete(payment.public_id, payload)
        second = self.payments.complete(payment.public_id, payload)
        self.assertEqual(first.reference, second.reference)
        self.assertEqual(Payment.objects.filter(order=self.order, status='succeeded').count(), 1)

    def test_start_reuses_open_payment_and_blocks_paid_orders(self):
        first = self.payments.start(self.order.pk, self.user)
        self.assertEqual(self.payments.start(self.order.pk, self.user).pk, first.pk)
        self.payments.complete(first.public_id, self._signed(first, 'success'))
        with self.assertRaises(PaymentError):
            self.payments.start(self.order.pk, self.user)

    def test_cannot_pay_someone_elses_order(self):
        with self.assertRaises(PaymentError):
            self.payments.start(self.order.pk, make_user())

    def test_cancelled_order_cannot_be_paid(self):
        payment = self.payments.start(self.order.pk, self.user)
        self.order_service.cancel(self.order.pk, self.user)
        result_error = None
        try:
            self.payments.complete(payment.public_id, self._signed(payment, 'success'))
        except PaymentError as error:
            result_error = error
        self.assertIsNotNone(result_error)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'unpaid')
        with self.assertRaises(PaymentError):
            self.payments.start(self.order.pk, self.user)

    def test_cancelling_a_paid_order_refunds_it(self):
        payment = self.payments.start(self.order.pk, self.user)
        self.payments.complete(payment.public_id, self._signed(payment, 'success'))
        self.order_service.cancel(self.order.pk, self.user)
        self.order.refresh_from_db(), payment.refresh_from_db()
        self.assertEqual((self.order.status, self.order.payment_status, payment.status), ('cancelled', 'refunded', 'refunded'))

    def test_sandbox_can_be_disabled(self):
        from django.test import override_settings
        with override_settings(HELSIN_SANDBOX_PAYMENT=False), self.assertRaises(PaymentError):
            self.payments.start(self.order.pk, self.user)


class InventoryServiceTests(TestCase):
    def test_adjust_writes_ledger(self):
        product = make_product(stock=5)
        staff = make_user(staff=True)
        service = InventoryService()
        movement = service.adjust(product.pk, 12, staff, 'ورود کالا')
        product.refresh_from_db()
        self.assertEqual((product.stock, movement.change, movement.stock_after, movement.reason), (12, 7, 12, 'restock'))
        service.adjust(product.pk, 10, staff)
        self.assertEqual(InventoryMovement.objects.filter(product=product).count(), 2)
        self.assertIsNone(service.adjust(product.pk, 10, staff))          # no change -> no movement
        with self.assertRaises(OrderError):
            service.adjust(product.pk, -1, staff)
