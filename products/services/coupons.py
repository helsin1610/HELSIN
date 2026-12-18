"""Coupon validation, discount calculation and redemption bookkeeping.

* Discount maths lives in small strategy objects keyed by ``Coupon.discount_type`` (Open/Closed).
* ``validate(..., lock=True)`` takes a row lock on the coupon so concurrent checkouts serialise and the
  usage limit cannot be over-redeemed; ``coupon_usage_within_limit`` is the database-level safety net.
"""
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from typing import Protocol

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from products.models import Coupon, CouponRedemption

from .errors import CouponError


class DiscountStrategy(Protocol):
    def amount(self, coupon: Coupon, subtotal: Decimal) -> Decimal: ...


class PercentageDiscount:
    def amount(self, coupon, subtotal):
        return (subtotal * coupon.value / Decimal(100)).quantize(Decimal(1), rounding=ROUND_DOWN)


class FixedAmountDiscount:
    def amount(self, coupon, subtotal):
        return Decimal(coupon.value)


DISCOUNT_STRATEGIES = {
    Coupon.PERCENT: PercentageDiscount(),
    Coupon.FIXED: FixedAmountDiscount(),
}


def compute_discount(coupon, subtotal, strategies=None):
    """Discount for ``subtotal`` (never negative, never above the subtotal, capped by the coupon maximum)."""
    strategy = (strategies or DISCOUNT_STRATEGIES)[coupon.discount_type]
    amount = strategy.amount(coupon, Decimal(subtotal))
    if coupon.max_discount_amount is not None:
        amount = min(amount, Decimal(coupon.max_discount_amount))
    return max(Decimal(0), min(amount, Decimal(subtotal)))


@dataclass(frozen=True)
class CouponResult:
    coupon: Coupon
    discount: Decimal


def normalize_code(code):
    return (code or '').strip().upper()


class CouponService:
    def __init__(self, clock=timezone.now, strategies=None):
        self._clock = clock
        self._strategies = strategies

    def validate(self, code, user, subtotal, *, lock=False):
        code = normalize_code(code)
        if not code:
            raise CouponError('کد تخفیف را وارد کنید.')
        if user is None or not user.is_authenticated:
            raise CouponError('برای استفاده از کد تخفیف ابتدا وارد حساب کاربری شوید.')
        queryset = Coupon.objects.select_for_update() if lock else Coupon.objects
        coupon = queryset.filter(code=code).first()
        if coupon is None or not coupon.is_active:
            raise CouponError('این کد تخفیف معتبر نیست.')
        now = self._clock()
        if coupon.starts_at and now < coupon.starts_at:
            raise CouponError('زمان استفاده از این کد تخفیف هنوز شروع نشده است.')
        if coupon.expires_at and now >= coupon.expires_at:
            raise CouponError('مهلت استفاده از این کد تخفیف به پایان رسیده است.')
        if Decimal(subtotal) < coupon.min_order_amount:
            raise CouponError('مبلغ سفارش برای استفاده از این کد تخفیف کافی نیست.')
        if coupon.usage_limit is not None and coupon.times_used >= coupon.usage_limit:
            raise CouponError('ظرفیت استفاده از این کد تخفیف تکمیل شده است.')
        used_by_user = CouponRedemption.objects.filter(coupon=coupon, user=user, released_at__isnull=True).count()
        if coupon.per_user_limit is not None and used_by_user >= coupon.per_user_limit:
            raise CouponError('شما قبلاً از این کد تخفیف استفاده کرده‌اید.')
        discount = compute_discount(coupon, subtotal, self._strategies)
        if discount <= 0:
            raise CouponError('این کد تخفیف برای سفارش شما مبلغی کم نمی‌کند.')
        return CouponResult(coupon=coupon, discount=discount)

    @transaction.atomic
    def redeem(self, coupon, user, order, amount):
        """Record the redemption.  Call inside the order transaction with the coupon row already locked."""
        updated = Coupon.objects.filter(pk=coupon.pk).update(times_used=F('times_used') + 1)
        if updated != 1:
            raise CouponError('این کد تخفیف معتبر نیست.')
        return CouponRedemption.objects.create(coupon=coupon, user=user, order=order, amount=amount)

    @transaction.atomic
    def release(self, order):
        """Give the usage back when an order is cancelled."""
        redemption = CouponRedemption.objects.select_for_update().filter(order=order, released_at__isnull=True).first()
        if redemption is None:
            return False
        redemption.released_at = self._clock()
        redemption.save(update_fields=['released_at'])
        Coupon.objects.filter(pk=redemption.coupon_id, times_used__gt=0).update(times_used=F('times_used') - 1)
        return True
