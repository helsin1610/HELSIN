"""Order placement, status transitions and cancellation.

Everything that mutates stock, coupons or order state happens inside ``transaction.atomic`` blocks.
Collaborators (pricing, inventory, coupons, number generator, refund handler, clock) are injected, so
the class depends on abstractions and each can be replaced in tests (Dependency Inversion).
"""
import secrets
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from products.models import Order, OrderItem, OrderStatusHistory

from .coupons import CouponService
from .errors import InsufficientStock, OrderError
from .inventory import InventoryService
from .pricing import PricingService

# Finite state machine for fulfilment status.  Payment state is tracked separately.
ALLOWED_TRANSITIONS = {
    'pending': {'processing', 'cancelled'},
    'processing': {'sent', 'cancelled'},
    'sent': {'completed'},
    'completed': set(),
    'cancelled': set(),
}
STAFF_CANCELLABLE = {'pending', 'processing'}
_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'          # no 0/O/1/I to avoid confusion


class RefundHandler(Protocol):
    def refund_order(self, order, actor=None): ...


class OrderNumberGenerator:
    def generate(self, now=None):
        now = now or timezone.localtime()
        suffix = ''.join(secrets.choice(_ALPHABET) for _ in range(6))
        return f'HS-{now:%y%m%d}-{suffix}'


@dataclass(frozen=True)
class ShippingDetails:
    full_name: str
    phone: str
    address: str
    postal_code: str = ''
    province: str = ''
    city: str = ''


@dataclass(frozen=True)
class PlacedOrder:
    order: Order
    created: bool                     # False when an idempotent duplicate request returned the existing order


class OrderService:
    def __init__(self, pricing=None, inventory=None, coupons=None, numbers=None, refunds: RefundHandler | None = None,
                 clock=timezone.now):
        self._coupons = coupons or CouponService()
        self._pricing = pricing or PricingService(coupons=self._coupons)
        self._inventory = inventory or InventoryService()
        self._numbers = numbers or OrderNumberGenerator()
        self._refunds = refunds
        self._clock = clock

    # ------------------------------------------------------------------ placing orders
    def place_order(self, user, lines, details: ShippingDetails, *, shipping_code=None, coupon_code=None,
                    idempotency_key=None, expected_total=None):
        """Create an order from ``lines`` = iterable of ``(product_id, quantity)``.

        Returns :class:`PlacedOrder`.  Raises :class:`OrderError` / ``InsufficientStock`` / ``CouponError``
        for business-rule failures; in that case nothing is written (the transaction rolls back).
        """
        merged = self._merge_lines(lines)
        if not merged:
            raise OrderError('سبد خرید خالی است.')
        if idempotency_key:
            existing = Order.objects.filter(user=user, idempotency_key=idempotency_key).first()
            if existing:
                return PlacedOrder(existing, False)
        try:
            with transaction.atomic():
                order, created = self._create(user, merged, details, shipping_code, coupon_code, idempotency_key, expected_total)
        except IntegrityError:
            # A concurrent duplicate submission with the same idempotency key won the race.
            existing = Order.objects.filter(user=user, idempotency_key=idempotency_key).first() if idempotency_key else None
            if existing:
                return PlacedOrder(existing, False)
            raise
        return PlacedOrder(order, created)

    def _create(self, user, merged, details, shipping_code, coupon_code, idempotency_key, expected_total):
        locked = self._inventory.lock_products(merged.keys())
        if idempotency_key:
            # Re-check once the product locks are held: a concurrent duplicate request has committed by now,
            # so this request must return that order instead of failing on stock it already consumed.
            existing = Order.objects.filter(user=user, idempotency_key=idempotency_key).first()
            if existing:
                return existing, False
        missing = set(merged) - set(locked)
        if missing:
            raise OrderError('یکی از محصولات سبد خرید دیگر وجود ندارد.')
        priced = [(locked[pk], qty) for pk, qty in sorted(merged.items())]
        for product, qty in priced:
            if not product.is_available:
                raise OrderError(f'«{product.name}» دیگر قابل سفارش نیست.')
            if product.stock < qty:
                raise InsufficientStock(product, product.stock)

        quote = self._pricing.quote(priced, user, coupon_code, shipping_code, lock_coupon=True, strict_coupon=True)
        if expected_total is not None and int(expected_total) != int(quote.total):
            raise OrderError('قیمت‌ها یا هزینه‌ها تغییر کرده‌اند. لطفاً خلاصه سفارش را دوباره بررسی کنید.')

        order = self._insert_order(user, details, quote, idempotency_key)
        OrderItem.objects.bulk_create([
            OrderItem(order=order, product=product, product_name=product.name, sku=product.sku or '',
                      unit_price=product.price, quantity=qty)
            for product, qty in priced
        ])
        for product, qty in priced:
            self._inventory.deduct(product, qty, order, actor=user)
        if quote.coupon is not None:
            self._coupons.redeem(quote.coupon, user, order, quote.discount)
        self._record(order, '', 'pending', user, 'ثبت سفارش')
        return order, True

    def _insert_order(self, user, details, quote, idempotency_key):
        for _ in range(5):
            number = self._numbers.generate()
            try:
                with transaction.atomic():                        # savepoint: a number collision must not poison the outer tx
                    return Order.objects.create(
                        user=user, order_number=number, full_name=details.full_name, phone=details.phone,
                        address=details.address, postal_code=details.postal_code, province=details.province,
                        city=details.city, subtotal=quote.subtotal, discount_total=quote.discount,
                        shipping_fee=quote.shipping_fee, total_price=quote.total, coupon=quote.coupon,
                        coupon_code=quote.coupon.code if quote.coupon else '', shipping_method=quote.shipping_code,
                        idempotency_key=idempotency_key or None)
            except IntegrityError:
                if Order.objects.filter(order_number=number).exists():
                    continue                                       # number collision -> try another
                raise
        raise OrderError('ثبت سفارش با خطا مواجه شد. دوباره تلاش کنید.')

    @staticmethod
    def _merge_lines(lines):
        merged = {}
        for product_id, qty in lines:
            qty = int(qty)
            if qty < 1 or qty > settings.HELSIN_MAX_CART_QUANTITY:
                raise OrderError('تعداد یکی از اقلام معتبر نیست.')
            merged[int(product_id)] = merged.get(int(product_id), 0) + qty
        return merged

    # ------------------------------------------------------------------ status changes
    def change_status(self, order_id, new_status, actor, note=''):
        """Staff status change validated against the transition table (cancellation is routed to :meth:`cancel`)."""
        if new_status == 'cancelled':
            return self.cancel(order_id, actor, by_staff=True, note=note)
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=order_id)
            if new_status == order.status:
                return order
            if new_status not in ALLOWED_TRANSITIONS.get(order.status, set()):
                raise OrderError('تغییر وضعیت از «%s» به «%s» مجاز نیست.' % (order.get_status_display(), dict(Order.STATUS_CHOICES).get(new_status, new_status)))
            old = order.status
            order.status = new_status
            order.save(update_fields=['status', 'updated_at'])
            self._record(order, old, new_status, actor, note)
            return order

    def cancel(self, order_id, actor, *, by_staff=False, note=''):
        """Cancel an order: restock, release the coupon and refund a paid order -- all or nothing."""
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=order_id)
            if order.status == 'cancelled':
                return order                                        # idempotent
            if by_staff:
                if not getattr(actor, 'is_staff', False):
                    raise OrderError('شما اجازه لغو این سفارش را ندارید.')
                if order.status not in STAFF_CANCELLABLE:
                    raise OrderError('این سفارش در وضعیت فعلی قابل لغو نیست.')
            else:
                if order.user_id != getattr(actor, 'pk', None):
                    raise OrderError('شما اجازه لغو این سفارش را ندارید.')
                if not order.can_customer_cancel:
                    raise OrderError('این سفارش دیگر قابل لغو نیست. با پشتیبانی تماس بگیرید.')

            items = list(order.items.select_related('product').order_by('product_id'))
            locked = self._inventory.lock_products([i.product_id for i in items])
            for item in items:
                self._inventory.restore(locked[item.product_id], item.quantity, order, actor=actor, note='لغو سفارش')
            self._coupons.release(order)
            if order.payment_status == 'paid':
                if self._refunds is None:
                    raise OrderError('بازپرداخت این سفارش پیکربندی نشده است.')
                self._refunds.refund_order(order, actor)
                order.refresh_from_db(fields=['payment_status'])
            old = order.status
            order.status = 'cancelled'
            order.cancelled_at = self._clock()
            order.save(update_fields=['status', 'cancelled_at', 'updated_at'])
            self._record(order, old, 'cancelled', actor, note or ('لغو توسط مدیر' if by_staff else 'لغو توسط مشتری'))
            return order

    @staticmethod
    def _record(order, old, new, actor, note):
        OrderStatusHistory.objects.create(
            order=order, from_status=old, to_status=new, note=note[:200],
            changed_by=actor if getattr(actor, 'pk', None) else None)
