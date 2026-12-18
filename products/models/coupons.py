"""Coupon models."""
from django.conf import settings
from django.db import models
from django.db.models import F, Q

from .base import money_field


class Coupon(models.Model):
    PERCENT = 'percent'
    FIXED = 'fixed'
    TYPE_CHOICES = [(PERCENT, 'درصدی'), (FIXED, 'مبلغ ثابت (تومان)')]

    code = models.CharField('کد کوپن', max_length=40, unique=True, help_text='به‌صورت حروف بزرگ ذخیره می‌شود.')
    description = models.CharField('توضیح', max_length=200, blank=True)
    discount_type = models.CharField('نوع تخفیف', max_length=10, choices=TYPE_CHOICES, default=PERCENT)
    value = money_field('مقدار تخفیف', help_text='درصد (۱ تا ۱۰۰) یا مبلغ به تومان')
    min_order_amount = money_field('حداقل مبلغ سفارش (تومان)', default=0)
    max_discount_amount = money_field('سقف مبلغ تخفیف (تومان)', null=True, blank=True)
    usage_limit = models.PositiveIntegerField('حداکثر دفعات استفاده (کل)', null=True, blank=True)
    per_user_limit = models.PositiveIntegerField('حداکثر دفعات استفاده برای هر کاربر', default=1)
    times_used = models.PositiveIntegerField('دفعات استفاده‌شده', default=0, editable=False)
    starts_at = models.DateTimeField('شروع اعتبار', null=True, blank=True)
    expires_at = models.DateTimeField('پایان اعتبار', null=True, blank=True)
    is_active = models.BooleanField('فعال', default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'کوپن تخفیف'
        verbose_name_plural = 'کوپن‌های تخفیف'
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(condition=Q(value__gt=0), name='coupon_value_positive'),
            models.CheckConstraint(condition=Q(discount_type='fixed') | Q(value__lte=100), name='coupon_percent_at_most_100'),
            models.CheckConstraint(condition=Q(usage_limit__isnull=True) | Q(times_used__lte=F('usage_limit')),
                                   name='coupon_usage_within_limit'),
            models.CheckConstraint(condition=Q(expires_at__isnull=True) | Q(starts_at__isnull=True) | Q(expires_at__gt=F('starts_at')),
                                   name='coupon_valid_period'),
        ]

    def __str__(self):
        return self.code

    def save(self, *args, **kwargs):
        self.code = (self.code or '').strip().upper()
        super().save(*args, **kwargs)


class CouponRedemption(models.Model):
    coupon = models.ForeignKey(Coupon, on_delete=models.PROTECT, related_name='redemptions', verbose_name='کوپن')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='coupon_redemptions', verbose_name='کاربر')
    order = models.OneToOneField('products.Order', on_delete=models.CASCADE, related_name='coupon_redemption', verbose_name='سفارش')
    amount = money_field('مبلغ تخفیف (تومان)')
    created_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField('آزادسازی (لغو سفارش)', null=True, blank=True)

    class Meta:
        verbose_name = 'استفاده از کوپن'
        verbose_name_plural = 'استفاده‌های کوپن'
        indexes = [models.Index(fields=['coupon', 'user'], name='redemption_coupon_user_idx')]

    def __str__(self):
        return f'{self.coupon.code} → سفارش {self.order_id}'
