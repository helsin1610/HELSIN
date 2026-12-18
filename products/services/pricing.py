"""Server-side price calculation.

The browser never supplies a price, a discount or a total: everything is derived here from the
authoritative database rows.  The same service renders the cart / checkout summary and produces the
numbers that are written into the order.
"""
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from .coupons import CouponService
from .errors import CouponError
from .shipping import ShippingRegistry, default_registry


@dataclass(frozen=True)
class PriceQuote:
    subtotal: Decimal
    discount: Decimal
    shipping_fee: Decimal
    total: Decimal
    shipping_code: str
    coupon: object | None = None
    coupon_error: str = ''

    @property
    def payable_subtotal(self):
        return self.subtotal - self.discount


class PricingService:
    def __init__(self, shipping: ShippingRegistry | None = None, coupons: CouponService | None = None):
        self._shipping = shipping or default_registry()
        self._coupons = coupons or CouponService()

    @property
    def shipping(self):
        return self._shipping

    def quote(self, lines, user=None, coupon_code=None, shipping_code=None, *, lock_coupon=False, strict_coupon=False):
        """Price a basket.

        ``lines`` is an iterable of ``(product, quantity)``.  An invalid coupon is reported through
        ``coupon_error`` (display) unless ``strict_coupon`` is set, in which case it raises (checkout).
        """
        subtotal = sum((Decimal(product.price) * quantity for product, quantity in lines), Decimal(0))
        discount, coupon, coupon_error = Decimal(0), None, ''
        if coupon_code:
            try:
                result = self._coupons.validate(coupon_code, user, subtotal, lock=lock_coupon)
                discount, coupon = result.discount, result.coupon
            except CouponError as error:
                if strict_coupon:
                    raise
                coupon_error = str(error)
        code = shipping_code or settings.HELSIN_DEFAULT_SHIPPING_METHOD
        method = self._shipping.get(code)
        shipping_fee = Decimal(0) if subtotal == 0 else method.quote(subtotal - discount)
        total = subtotal - discount + shipping_fee
        return PriceQuote(subtotal=subtotal, discount=discount, shipping_fee=shipping_fee, total=total,
                          shipping_code=code, coupon=coupon, coupon_error=coupon_error)
