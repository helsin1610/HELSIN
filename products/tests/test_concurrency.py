"""Real multi-threaded tests (each thread has its own PostgreSQL connection and transaction).

They prove the locking design: no overselling, no coupon over-redemption, no duplicate order for one
idempotency key, no double payment.  Skipped automatically on databases without row locking (SQLite).
"""
import threading

from django.db import connection
from django.test import TransactionTestCase, skipUnlessDBFeature

from products.models import Coupon, InventoryMovement, Order, Payment
from products.services import ShippingDetails, build_order_service, build_payment_service
from products.services.errors import CouponError, InsufficientStock
from tests.factories import make_coupon, make_product, make_user

DETAILS = ShippingDetails(full_name='مشتری', phone='09121234567', address='تهران، خیابان آزمایش ۱۰')


def run_concurrently(jobs):
    """Run each callable in its own thread, released together by a barrier.  Returns ``[result | exception]``."""
    barrier = threading.Barrier(len(jobs))
    results = [None] * len(jobs)

    def worker(index, job):
        try:
            barrier.wait(timeout=10)
            results[index] = job()
        except Exception as error:               # noqa: BLE001 - the test inspects the exception type
            results[index] = error
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(i, job)) for i, job in enumerate(jobs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return results


@skipUnlessDBFeature('has_select_for_update')
class ConcurrentCheckoutTests(TransactionTestCase):
    def test_last_unit_cannot_be_sold_twice(self):
        product = make_product(price=100000, stock=1)
        users = [make_user() for _ in range(2)]
        service = build_order_service()
        results = run_concurrently([lambda u=u: service.place_order(u, [(product.pk, 1)], DETAILS) for u in users])
        successes = [r for r in results if not isinstance(r, Exception)]
        failures = [r for r in results if isinstance(r, Exception)]
        self.assertEqual(len(successes), 1, results)
        self.assertEqual(len(failures), 1)
        self.assertIsInstance(failures[0], InsufficientStock)
        product.refresh_from_db()
        self.assertEqual(product.stock, 0)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(InventoryMovement.objects.filter(product=product).count(), 1)

    def test_ten_buyers_three_units(self):
        product = make_product(price=50000, stock=3)
        users = [make_user() for _ in range(10)]
        service = build_order_service()
        results = run_concurrently([lambda u=u: service.place_order(u, [(product.pk, 1)], DETAILS) for u in users])
        ok = [r for r in results if not isinstance(r, Exception)]
        self.assertEqual(len(ok), 3, results)
        self.assertTrue(all(isinstance(r, InsufficientStock) for r in results if isinstance(r, Exception)))
        product.refresh_from_db()
        self.assertEqual(product.stock, 0)
        self.assertEqual(Order.objects.count(), 3)
        self.assertEqual(sum(m.change for m in InventoryMovement.objects.filter(product=product)), -3)

    def test_opposite_product_order_does_not_deadlock(self):
        a, b = make_product(stock=5), make_product(stock=5)
        users = [make_user() for _ in range(2)]
        service = build_order_service()
        results = run_concurrently([
            lambda: service.place_order(users[0], [(a.pk, 1), (b.pk, 1)], DETAILS),
            lambda: service.place_order(users[1], [(b.pk, 1), (a.pk, 1)], DETAILS),
        ])
        self.assertFalse(any(isinstance(r, Exception) for r in results), results)
        a.refresh_from_db(), b.refresh_from_db()
        self.assertEqual((a.stock, b.stock), (3, 3))

    def test_coupon_with_one_use_cannot_be_over_redeemed(self):
        product = make_product(price=1000000, stock=10)
        make_coupon('LAST1', usage_limit=1, per_user_limit=1)
        users = [make_user() for _ in range(4)]
        service = build_order_service()
        results = run_concurrently([lambda u=u: service.place_order(u, [(product.pk, 1)], DETAILS, coupon_code='LAST1') for u in users])
        ok = [r for r in results if not isinstance(r, Exception)]
        self.assertEqual(len(ok), 1, results)
        self.assertTrue(all(isinstance(r, CouponError) for r in results if isinstance(r, Exception)))
        coupon = Coupon.objects.get(code='LAST1')
        self.assertEqual(coupon.times_used, 1)
        self.assertEqual(Order.objects.filter(coupon=coupon).count(), 1)
        product.refresh_from_db()
        self.assertEqual(product.stock, 9)                       # failed attempts rolled their deductions back

    def test_same_user_same_coupon_double_submit(self):
        product = make_product(price=1000000, stock=10)
        make_coupon('ONCEUSER', per_user_limit=1)
        user = make_user()
        service = build_order_service()
        results = run_concurrently([lambda: service.place_order(user, [(product.pk, 1)], DETAILS, coupon_code='ONCEUSER') for _ in range(3)])
        self.assertEqual(len([r for r in results if not isinstance(r, Exception)]), 1, results)
        self.assertEqual(Order.objects.filter(user=user).count(), 1)

    def test_same_idempotency_key_creates_exactly_one_order(self):
        product = make_product(price=100000, stock=2)             # stock only covers ONE of the duplicate requests
        user = make_user()
        service = build_order_service()
        key = 'c' * 32
        results = run_concurrently([lambda: service.place_order(user, [(product.pk, 2)], DETAILS, idempotency_key=key) for _ in range(5)])
        self.assertFalse(any(isinstance(r, Exception) for r in results), results)
        self.assertEqual(len({r.order.pk for r in results}), 1)
        self.assertEqual(sum(1 for r in results if r.created), 1)
        self.assertEqual(Order.objects.count(), 1)
        product.refresh_from_db()
        self.assertEqual(product.stock, 0)


@skipUnlessDBFeature('has_select_for_update')
class ConcurrentPaymentTests(TransactionTestCase):
    def test_parallel_success_callbacks_record_one_payment(self):
        user = make_user()
        product = make_product(price=100000, stock=5)
        order = build_order_service().place_order(user, [(product.pk, 1)], DETAILS).order
        payments = build_payment_service()
        payment = payments.start(order.pk, user)
        payload = {'outcome': 'success', 'signature': payments.provider.sign(payment, 'success')}
        results = run_concurrently([lambda: build_payment_service().complete(payment.public_id, payload) for _ in range(5)])
        self.assertFalse(any(isinstance(r, Exception) for r in results), results)
        self.assertEqual(Payment.objects.filter(order=order, status='succeeded').count(), 1)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'paid')

    def test_cancel_and_pay_race_leaves_consistent_state(self):
        user = make_user()
        product = make_product(price=100000, stock=5)
        service = build_order_service()
        order = service.place_order(user, [(product.pk, 1)], DETAILS).order
        payments = build_payment_service()
        payment = payments.start(order.pk, user)
        payload = {'outcome': 'success', 'signature': payments.provider.sign(payment, 'success')}
        run_concurrently([
            lambda: build_order_service().cancel(order.pk, user),
            lambda: build_payment_service().complete(payment.public_id, payload),
        ])
        order.refresh_from_db(), product.refresh_from_db()
        # Whichever won, the end state must be coherent: a cancelled order is never "paid", and stock is restored exactly once.
        self.assertIn((order.status, order.payment_status), {('cancelled', 'unpaid'), ('cancelled', 'refunded'), ('pending', 'paid')})
        self.assertEqual(product.stock, 5 if order.status == 'cancelled' else 4)
