"""Business-logic layer (services).

Views and API endpoints stay thin and call these services.  The ``build_*`` functions are the single
*composition root*: the only place that decides which concrete collaborators are wired together.
"""
from .coupons import CouponService
from .inventory import InventoryService
from .orders import OrderService, ShippingDetails
from .payments import PaymentService
from .pricing import PricingService
from .shipping import default_registry


def build_pricing_service():
    return PricingService(shipping=default_registry(), coupons=CouponService())


def build_payment_service():
    return PaymentService()


def build_order_service():
    coupons = CouponService()
    return OrderService(pricing=PricingService(shipping=default_registry(), coupons=coupons),
                        inventory=InventoryService(), coupons=coupons, refunds=PaymentService())


__all__ = ['build_pricing_service', 'build_payment_service', 'build_order_service', 'OrderService',
           'ShippingDetails', 'PaymentService', 'PricingService', 'InventoryService', 'CouponService']
