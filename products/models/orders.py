"""Order models: Order, OrderItem, OrderStatusHistory."""
from django.conf import settings
from django.db import models
from django.db.models import F, Q

from .base import money_field


class Order(models.Model):
    # Existing choices (kept unchanged so historical rows stay valid).
    STATUS_CHOICES = [
        ('pending', 'در انتظار بررسی'), ('processing', 'در حال آماده‌سازی'), ('sent', 'ارسال‌شده'),
        ('completed', 'تکمیل‌شده'), ('cancelled', 'لغوشده'),
    ]
    # Payment state is tracked separately from fulfilment state.
    PAYMENT_CHOICES = [
        ('unpaid', 'پرداخت‌نشده'), ('paid', 'پرداخت‌شده'), ('failed', 'پرداخت ناموفق'), ('refunded', 'مسترد شده'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='helsin_orders', verbose_name='کاربر')
    order_number = models.CharField('شماره سفارش', max_length=24, unique=True, null=True, blank=True, editable=False)
    full_name = models.CharField('نام و نام خانوادگی', max_length=150)
    phone = models.CharField('شماره تماس', max_length=20)
    province = models.CharField('استان', max_length=60, blank=True)
    city = models.CharField('شهر', max_length=60, blank=True)
    address = models.TextField('نشانی کامل')
    postal_code = models.CharField('کد پستی', max_length=20, blank=True)
    status = models.CharField('وضعیت سفارش', max_length=20, choices=STATUS_CHOICES, default='pending')
    payment_status = models.CharField('وضعیت پرداخت', max_length=20, choices=PAYMENT_CHOICES, default='unpaid')
    subtotal = money_field('جمع اقلام (تومان)', default=0)
    discount_total = money_field('تخفیف (تومان)', default=0)
    shipping_fee = money_field('هزینه ارسال (تومان)', default=0)
    total_price = money_field('مبلغ کل (تومان)', default=0)
    coupon = models.ForeignKey('products.Coupon', verbose_name='کوپن', on_delete=models.SET_NULL,
                               null=True, blank=True, related_name='orders')
    coupon_code = models.CharField('کد کوپن (ثبت‌شده هنگام خرید)', max_length=40, blank=True)
    shipping_method = models.CharField('روش ارسال', max_length=30, default='standard')
    idempotency_key = models.CharField(max_length=64, null=True, blank=True, editable=False)
    created_at = models.DateTimeField('زمان ثبت', auto_now_add=True)
    updated_at = models.DateTimeField('آخرین تغییر', auto_now=True)
    cancelled_at = models.DateTimeField('زمان لغو', null=True, blank=True)

    class Meta:
        verbose_name = 'سفارش'
        verbose_name_plural = 'سفارش‌ها'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at'], name='order_user_created_idx'),
            models.Index(fields=['status', '-created_at'], name='order_status_created_idx'),
            models.Index(fields=['payment_status'], name='order_payment_status_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(subtotal__gte=0, discount_total__gte=0, shipping_fee__gte=0, total_price__gte=0),
                name='order_amounts_non_negative'),
            models.CheckConstraint(condition=Q(discount_total__lte=F('subtotal')), name='order_discount_within_subtotal'),
            models.CheckConstraint(
                condition=Q(total_price=F('subtotal') - F('discount_total') + F('shipping_fee')),
                name='order_total_is_consistent'),
            models.UniqueConstraint(fields=['user', 'idempotency_key'], name='order_unique_idempotency_per_user',
                                    condition=Q(idempotency_key__isnull=False)),
        ]

    def __str__(self):
        return f'سفارش {self.order_number or self.pk} - {self.full_name}'

    @property
    def reference(self):
        return self.order_number or f'#{self.pk}'

    @property
    def is_cancelled(self):
        return self.status == 'cancelled'

    @property
    def can_customer_cancel(self):
        return self.status == 'pending'

    @property
    def can_pay(self):
        return self.payment_status in {'unpaid', 'failed'} and self.status not in {'cancelled', 'completed'}


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', verbose_name='سفارش')
    product = models.ForeignKey('products.Product', on_delete=models.PROTECT, related_name='order_items', verbose_name='محصول')
    # Historical snapshot of what was bought, independent of later catalog edits.
    product_name = models.CharField('نام محصول هنگام خرید', max_length=180)
    sku = models.CharField('کد محصول هنگام خرید', max_length=40, blank=True)
    unit_price = money_field('قیمت واحد (تومان)')
    quantity = models.PositiveIntegerField('تعداد', default=1)

    class Meta:
        verbose_name = 'قلم سفارش'
        verbose_name_plural = 'اقلام سفارش'
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gte=1), name='orderitem_quantity_positive'),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name='orderitem_unit_price_non_negative'),
            models.UniqueConstraint(fields=['order', 'product'], name='orderitem_unique_product_per_order'),
        ]

    def __str__(self):
        return f'{self.product_name} × {self.quantity}'

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='status_history', verbose_name='سفارش')
    from_status = models.CharField('از وضعیت', max_length=20, blank=True)
    to_status = models.CharField('به وضعیت', max_length=20)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name='تغییر توسط', null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name='+')
    note = models.CharField('توضیح', max_length=200, blank=True)
    created_at = models.DateTimeField('زمان', auto_now_add=True)

    class Meta:
        verbose_name = 'تاریخچه وضعیت سفارش'
        verbose_name_plural = 'تاریخچه وضعیت سفارش‌ها'
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'{self.order_id}: {self.from_status or "—"} → {self.to_status}'
