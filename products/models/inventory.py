"""Inventory movement ledger."""
from django.conf import settings
from django.db import models
from django.db.models import Q


class InventoryMovement(models.Model):
    SALE = 'sale'
    CANCELLATION = 'cancellation'
    RESTOCK = 'restock'
    ADJUSTMENT = 'adjustment'
    REASON_CHOICES = [
        (SALE, 'فروش'), (CANCELLATION, 'بازگشت به انبار (لغو سفارش)'),
        (RESTOCK, 'ورود کالا'), (ADJUSTMENT, 'اصلاح دستی موجودی'),
    ]

    product = models.ForeignKey('products.Product', on_delete=models.PROTECT, related_name='inventory_movements', verbose_name='محصول')
    order = models.ForeignKey('products.Order', on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='inventory_movements', verbose_name='سفارش')
    change = models.IntegerField('تغییر موجودی', help_text='منفی = کاهش، مثبت = افزایش')
    stock_after = models.PositiveIntegerField('موجودی پس از تغییر')
    reason = models.CharField('دلیل', max_length=20, choices=REASON_CHOICES)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='+', verbose_name='انجام‌دهنده')
    note = models.CharField('توضیح', max_length=200, blank=True)
    created_at = models.DateTimeField('زمان', auto_now_add=True)

    class Meta:
        verbose_name = 'گردش موجودی'
        verbose_name_plural = 'گردش موجودی'
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['product', '-created_at'], name='movement_product_created_idx')]
        constraints = [models.CheckConstraint(condition=~Q(change=0), name='movement_change_non_zero')]

    def __str__(self):
        return f'{self.product_id}: {self.change:+d} ({self.reason})'
