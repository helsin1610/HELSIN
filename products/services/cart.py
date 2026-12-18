"""Session-backed shopping cart.

The session stores only ``{product_id: quantity}`` -- never prices or names -- so there is nothing for a
client to tamper with.  Prices, availability and stock are always re-read from the database.
"""
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from products.models import Product

from .errors import CartError, InsufficientStock

SESSION_KEY = 'cart'


@dataclass(frozen=True)
class CartLine:
    product: Product
    quantity: int
    problem: str = ''

    @property
    def unit_price(self):
        return Decimal(self.product.price)

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class SessionCart:
    def __init__(self, session, max_quantity=None):
        self._session = session
        self._max = max_quantity or settings.HELSIN_MAX_CART_QUANTITY

    # -- raw storage -----------------------------------------------------
    def _raw(self):
        data = self._session.get(SESSION_KEY, {})
        if not isinstance(data, dict):
            return {}
        clean = {}
        for key, value in data.items():
            try:
                pk, qty = int(key), int(value)
            except (TypeError, ValueError):
                continue
            if pk > 0 and qty > 0:
                clean[str(pk)] = min(qty, self._max)
        return clean

    def _save(self, data):
        self._session[SESSION_KEY] = data
        self._session.modified = True

    # -- commands --------------------------------------------------------
    def add(self, product_id, quantity=1):
        quantity = self._valid_quantity(quantity)
        product = Product.objects.filter(pk=product_id, is_available=True).first()
        if product is None:
            raise CartError('این محصول در دسترس نیست.')
        data = self._raw()
        wanted = data.get(str(product.pk), 0) + quantity
        if product.stock <= 0 or wanted > product.stock:
            raise InsufficientStock(product, product.stock)
        data[str(product.pk)] = min(wanted, self._max)
        self._save(data)
        return product, data[str(product.pk)]

    def set_quantity(self, product_id, quantity):
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise CartError('تعداد واردشده معتبر نیست.') from None
        data = self._raw()
        if quantity <= 0:
            data.pop(str(product_id), None)
            self._save(data)
            return None
        quantity = self._valid_quantity(quantity)
        product = Product.objects.filter(pk=product_id, is_available=True).first()
        if product is None:
            data.pop(str(product_id), None)
            self._save(data)
            raise CartError('این محصول دیگر در دسترس نیست.')
        if quantity > product.stock:
            raise InsufficientStock(product, product.stock)
        data[str(product.pk)] = quantity
        self._save(data)
        return product

    def remove(self, product_id):
        data = self._raw()
        data.pop(str(product_id), None)
        self._save(data)

    def clear(self):
        self._save({})

    # -- queries ---------------------------------------------------------
    def lines(self):
        """Cart lines in a single query; unavailable products are dropped, stock problems are flagged."""
        data = self._raw()
        if not data:
            return []
        products = Product.objects.select_related('category', 'brand').in_bulk([int(k) for k in data], field_name='pk')
        lines = []
        for key, qty in data.items():
            product = products.get(int(key))
            if product is None or not product.is_available:
                continue
            problem = ''
            if product.stock <= 0:
                problem = 'این محصول ناموجود شده است.'
            elif qty > product.stock:
                problem = f'موجودی فقط {product.stock} عدد است.'
            lines.append(CartLine(product=product, quantity=qty, problem=problem))
        return lines

    def item_count(self):
        return sum(self._raw().values())

    def _valid_quantity(self, quantity):
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise CartError('تعداد واردشده معتبر نیست.') from None
        if quantity < 1:
            raise CartError('تعداد باید حداقل ۱ باشد.')
        return min(quantity, self._max)
