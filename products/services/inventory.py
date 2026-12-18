"""Inventory control: row locking, deduction, restoration and the movement ledger.

Concurrency rule: products are locked with ``SELECT ... FOR UPDATE`` **in primary-key order** so two
checkouts that share products can never deadlock, and the second one sees the stock left by the first.
The ``stock >= 0`` CHECK on the column (PositiveIntegerField) is the last line of defence against overselling.
"""
from django.db import transaction
from django.utils import timezone

from products.models import InventoryMovement, Product

from .errors import InsufficientStock, OrderError


class InventoryService:
    def lock_products(self, product_ids):
        """Lock the given products (must be called inside ``transaction.atomic``).  Returns ``{pk: product}``."""
        ids = sorted(set(product_ids))
        # of=('self',): lock only the product rows (PostgreSQL cannot lock the nullable side of the brand outer join).
        products = (Product.objects.select_for_update(of=('self',)).select_related('category', 'brand')
                    .filter(pk__in=ids).order_by('pk'))
        return {product.pk: product for product in products}

    def deduct(self, product, quantity, order, actor=None):
        """Sell ``quantity`` units of an already-locked product."""
        if not product.is_available:
            raise OrderError(f'«{product.name}» دیگر قابل سفارش نیست.')
        if product.stock < quantity:
            raise InsufficientStock(product, product.stock)
        return self._move(product, -quantity, InventoryMovement.SALE, order, actor, '')

    def restore(self, product, quantity, order, actor=None, reason=InventoryMovement.CANCELLATION, note=''):
        return self._move(product, quantity, reason, order, actor, note)

    @transaction.atomic
    def adjust(self, product_id, new_stock, actor=None, note=''):
        """Administrative stock correction, recorded in the ledger."""
        if new_stock < 0:
            raise OrderError('موجودی نمی‌تواند منفی باشد.')
        product = Product.objects.select_for_update().get(pk=product_id)
        delta = new_stock - product.stock
        if delta == 0:
            return None
        reason = InventoryMovement.RESTOCK if delta > 0 else InventoryMovement.ADJUSTMENT
        return self._move(product, delta, reason, None, actor, note)

    def _move(self, product, delta, reason, order, actor, note):
        new_stock = product.stock + delta
        if new_stock < 0:
            raise InsufficientStock(product, product.stock)
        Product.objects.filter(pk=product.pk).update(stock=new_stock, updated_at=timezone.now())
        product.stock = new_stock
        return InventoryMovement.objects.create(
            product=product, order=order, change=delta, stock_after=new_stock, reason=reason,
            actor=actor if getattr(actor, 'pk', None) else None, note=note)
