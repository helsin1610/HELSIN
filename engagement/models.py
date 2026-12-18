"""Customer engagement models: favorites and product reviews."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favorites', verbose_name='کاربر')
    product = models.ForeignKey('products.Product', on_delete=models.CASCADE, related_name='favorited_by', verbose_name='محصول')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'علاقه‌مندی'
        verbose_name_plural = 'علاقه‌مندی‌ها'
        ordering = ['-created_at']
        constraints = [models.UniqueConstraint(fields=['user', 'product'], name='favorite_unique_user_product')]

    def __str__(self):
        return f'{self.user_id} ♥ {self.product_id}'


class Review(models.Model):
    PENDING, APPROVED, REJECTED = 'pending', 'approved', 'rejected'
    STATUS_CHOICES = [(PENDING, 'در انتظار تأیید'), (APPROVED, 'تأیید شده'), (REJECTED, 'رد شده')]

    product = models.ForeignKey('products.Product', on_delete=models.CASCADE, related_name='reviews', verbose_name='محصول')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews', verbose_name='کاربر')
    rating = models.PositiveSmallIntegerField('امتیاز (۱ تا ۵)', validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField('عنوان', max_length=100, blank=True)
    body = models.TextField('متن نظر', max_length=1500)
    status = models.CharField('وضعیت', max_length=10, choices=STATUS_CHOICES, default=PENDING)
    is_verified_purchase = models.BooleanField('خرید تأییدشده', default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    moderated_at = models.DateTimeField(null=True, blank=True)
    moderated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name='+', verbose_name='بررسی‌کننده')

    class Meta:
        verbose_name = 'نظر'
        verbose_name_plural = 'نظرات'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['product', 'status'], name='review_product_status_idx')]
        constraints = [
            # Review policy: one review per customer per product.
            models.UniqueConstraint(fields=['product', 'user'], name='review_unique_user_product'),
            models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name='review_rating_between_1_and_5'),
        ]

    def __str__(self):
        return f'{self.product_id}: {self.rating}★ by {self.user_id}'
