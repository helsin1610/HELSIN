"""Shipping methods (Strategy pattern + registry).

Open/Closed: a new carrier or pricing rule is added by registering one more object that satisfies
:class:`ShippingMethod`; no existing pricing or order code changes.
"""
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from django.conf import settings

from .errors import OrderError


class ShippingMethod(Protocol):
    """The only operations the pricing code depends on (Interface Segregation)."""
    code: str
    title: str

    def quote(self, payable_subtotal: Decimal) -> Decimal: ...


@dataclass(frozen=True)
class FlatRateShipping:
    """Flat fee, optionally free above a threshold.  Values are sample policy configuration."""
    code: str
    title: str
    fee: Decimal
    free_over: Decimal | None = None

    def quote(self, payable_subtotal):
        if self.free_over is not None and payable_subtotal >= self.free_over:
            return Decimal(0)
        return self.fee


class ShippingRegistry:
    def __init__(self, methods=()):
        self._methods = {}
        for method in methods:
            self.register(method)

    def register(self, method):
        self._methods[method.code] = method

    def get(self, code):
        try:
            return self._methods[code]
        except KeyError:
            raise OrderError('روش ارسال انتخاب‌شده معتبر نیست.') from None

    def all(self):
        return list(self._methods.values())

    def choices(self):
        return [(m.code, m.title) for m in self._methods.values()]


def default_registry():
    """Build the registry from ``settings.HELSIN_SHIPPING_METHODS``."""
    methods = []
    for code, cfg in settings.HELSIN_SHIPPING_METHODS.items():
        free_over = cfg.get('free_over')
        methods.append(FlatRateShipping(
            code=code, title=cfg['title'], fee=Decimal(cfg['fee']),
            free_over=Decimal(free_over) if free_over is not None else None))
    return ShippingRegistry(methods)
