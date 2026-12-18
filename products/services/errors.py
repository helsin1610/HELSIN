"""Domain exceptions.  ``str(error)`` is always a user-presentable Persian message."""


class StoreError(Exception):
    """Base class for expected business-rule failures."""


class CartError(StoreError):
    pass


class InsufficientStock(CartError):
    def __init__(self, product, available):
        self.product = product
        self.available = available
        if available <= 0:
            message = f'«{product.name}» در حال حاضر ناموجود است.'
        else:
            message = f'موجودی «{product.name}» فقط {available} عدد است.'
        super().__init__(message)


class CouponError(StoreError):
    pass


class OrderError(StoreError):
    pass


class PaymentError(StoreError):
    pass
