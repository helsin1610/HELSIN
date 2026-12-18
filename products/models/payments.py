"""Payment model.  Payment state is deliberately independent of the order's fulfilment status."""
import uuid

from django.db import models
from django.db.models import Q

from .base import money_field


class Payment(models.Model):
    INITIATED = 'initiated'
    SUCCEEDED = 'succeeded'
    FAILED = 'failed'
    REFUNDED = 'refunded'
    STATUS_CHOICES = [
        (INITIATED, 'آغاز شده'), (SUCCEEDED, 'موفق'), (FAILED, 'ناموفق'), (REFUNDED, 'مسترد شده'),
    ]

    public_id = models.UUIDField('شناسه عمومی', default=uuid.uuid4, unique=True, editable=False)
    order = models.ForeignKey('products.Order', on_delete=models.PROTECT, related_name='payments', verbose_name='سفارش')
    provider = models.CharField('درگاه', max_length=30)
    amount = money_field('مبلغ (تومان)')
    status = models.CharField('وضعیت', max_length=12, choices=STATUS_CHOICES, default=INITIATED)
    reference = models.CharField('شناسه تراکنش درگاه', max_length=64, blank=True)
    failure_reason = models.CharField('دلیل ناموفق بودن', max_length=200, blank=True)
    is_sandbox = models.BooleanField('آزمایشی (Sandbox)', default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'پرداخت'
        verbose_name_plural = 'پرداخت‌ها'
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name='payment_amount_positive'),
            # At most one *successful* payment per order -> duplicate payment processing is rejected by the database itself.
            models.UniqueConstraint(fields=['order'], condition=Q(status='succeeded'),
                                    name='payment_one_success_per_order'),
            models.UniqueConstraint(fields=['provider', 'reference'], condition=~Q(reference=''),
                                    name='payment_unique_provider_reference'),
        ]

    def __str__(self):
        return f'{self.provider}:{self.public_id} ({self.status})'
