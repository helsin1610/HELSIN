from django.contrib import admin, messages

from .models import Favorite, Review
from .services import ReviewService


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('product', 'user', 'rating', 'status', 'is_verified_purchase', 'created_at')
    list_filter = ('status', 'rating', 'is_verified_purchase')
    search_fields = ('product__name', 'user__username', 'title', 'body')
    readonly_fields = ('product', 'user', 'rating', 'title', 'body', 'is_verified_purchase', 'created_at',
                       'moderated_at', 'moderated_by')
    actions = ['approve_reviews', 'reject_reviews']

    def has_add_permission(self, request):
        return False

    @admin.action(description='تأیید نظرهای انتخاب‌شده')
    def approve_reviews(self, request, queryset):
        service = ReviewService()
        for review in queryset:
            service.moderate(review, Review.APPROVED, request.user)
        self.message_user(request, f'{queryset.count()} نظر تأیید شد.', messages.SUCCESS)

    @admin.action(description='رد نظرهای انتخاب‌شده')
    def reject_reviews(self, request, queryset):
        service = ReviewService()
        for review in queryset:
            service.moderate(review, Review.REJECTED, request.user)
        self.message_user(request, f'{queryset.count()} نظر رد شد.', messages.WARNING)


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ('user', 'product', 'created_at')
    search_fields = ('user__username', 'product__name')

    def has_add_permission(self, request):
        return False
