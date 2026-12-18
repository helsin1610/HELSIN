"""Payments: provider abstraction, a clearly-identified SANDBOX provider and the payment workflow.

No real gateway is integrated: that requires merchant credentials and the provider's documentation.
``SandboxPaymentProvider`` is a development test double.  Its "gateway" page is rendered by this site and
labelled as a test.  Success is only recorded when the callback carries a valid HMAC signature produced
server-side, so a plain query-string ``?status=success`` can never mark an order as paid.
No card data is ever collected or stored.
"""
import hashlib
import hmac
import uuid
from dataclasses import dataclass
from typing import Mapping, Protocol

from django.conf import settings
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from products.models import Order, Payment

from .errors import PaymentError


@dataclass(frozen=True)
class Verification:
    success: bool
    reference: str = ''
    reason: str = ''


class PaymentProvider(Protocol):
    code: str
    is_sandbox: bool

    def gateway_url(self, payment: Payment) -> str: ...
    def verify(self, payment: Payment, payload: Mapping) -> Verification: ...
    def refund(self, payment: Payment) -> bool: ...


class SandboxPaymentProvider:
    code = 'sandbox'
    is_sandbox = True

    def sign(self, payment, outcome):
        message = f'{payment.public_id}:{int(payment.amount)}:{outcome}'.encode()
        return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()

    def gateway_url(self, payment):
        return reverse('products:sandbox_gateway', args=[payment.public_id])

    def verify(self, payment, payload):
        outcome = str(payload.get('outcome', ''))
        signature = str(payload.get('signature', ''))
        if outcome not in {'success', 'failure'}:
            return Verification(False, reason='نتیجه پرداخت نامعتبر است.')
        if not hmac.compare_digest(signature, self.sign(payment, outcome)):
            return Verification(False, reason='امضای پاسخ درگاه معتبر نیست.')
        if outcome == 'success':
            return Verification(True, reference=f'SBX-{uuid.uuid4().hex[:16].upper()}')
        return Verification(False, reason='پرداخت توسط کاربر لغو یا ناموفق اعلام شد (آزمایشی).')

    def refund(self, payment):
        return True


class PaymentService:
    def __init__(self, provider: PaymentProvider | None = None, clock=timezone.now):
        self._provider = provider or SandboxPaymentProvider()
        self._clock = clock

    @property
    def provider(self):
        return self._provider

    def _ensure_enabled(self):
        if self._provider.is_sandbox and not settings.HELSIN_SANDBOX_PAYMENT:
            raise PaymentError('درگاه پرداخت آزمایشی غیرفعال است و درگاه واقعی پیکربندی نشده است.')

    def start(self, order_id, user):
        """Begin (or resume) a payment for the user's own order."""
        self._ensure_enabled()
        with transaction.atomic():
            order = Order.objects.select_for_update().filter(pk=order_id, user=user).first()
            if order is None:
                raise PaymentError('سفارش یافت نشد.')
            if not order.can_pay:
                raise PaymentError('این سفارش در وضعیت فعلی قابل پرداخت نیست.')
            payment = order.payments.filter(status=Payment.INITIATED, provider=self._provider.code).first()
            if payment is None:
                payment = Payment.objects.create(order=order, provider=self._provider.code, amount=order.total_price,
                                                 is_sandbox=self._provider.is_sandbox)
            return payment

    def complete(self, public_id, payload):
        """Finish a payment from the gateway callback.  Idempotent; success needs a verified provider response."""
        self._ensure_enabled()
        with transaction.atomic():
            payment = Payment.objects.select_for_update().select_related('order').filter(public_id=public_id).first()
            if payment is None:
                raise PaymentError('تراکنش یافت نشد.')
            if payment.status in {Payment.SUCCEEDED, Payment.REFUNDED}:
                return payment                                           # duplicate callback -> no second effect
            order = Order.objects.select_for_update().get(pk=payment.order_id)
            result = self._provider.verify(payment, payload)
            now = self._clock()
            if result.success:
                if order.status == 'cancelled':
                    raise PaymentError('سفارش لغو شده است و پرداخت پذیرفته نمی‌شود.')
                payment.status, payment.reference, payment.verified_at = Payment.SUCCEEDED, result.reference, now
                order.payment_status = 'paid'
            else:
                payment.status, payment.failure_reason = Payment.FAILED, result.reason[:200]
                order.payment_status = 'failed'
            try:
                with transaction.atomic():
                    payment.save()
            except IntegrityError:
                raise PaymentError('برای این سفارش پرداخت موفق دیگری ثبت شده است.') from None
            order.save(update_fields=['payment_status', 'updated_at'])
            return payment

    def refund_order(self, order, actor=None):
        """Refund the successful payment of ``order`` (used by order cancellation)."""
        payment = Payment.objects.select_for_update().filter(order=order, status=Payment.SUCCEEDED).first()
        if payment is None:
            raise PaymentError('پرداخت موفقی برای بازپرداخت یافت نشد.')
        if not self._provider.refund(payment):
            raise PaymentError('بازپرداخت توسط درگاه انجام نشد.')
        payment.status = Payment.REFUNDED
        payment.save(update_fields=['status', 'updated_at'])
        order.payment_status = 'refunded'
        order.save(update_fields=['payment_status', 'updated_at'])
        return payment
