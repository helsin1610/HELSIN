"""Read-side queries for reviews and favorites."""
from django.db.models import Avg, Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce

from products.models import OrderItem

from .models import Favorite, Review


def with_rating_stats(queryset):
    """Annotate ``avg_rating`` and ``review_count`` (approved reviews only) using correlated subqueries."""
    approved = Review.objects.filter(product=OuterRef('pk'), status=Review.APPROVED).values('product')
    avg = approved.annotate(v=Avg('rating')).values('v')
    count = approved.annotate(v=Count('pk')).values('v')
    return queryset.annotate(avg_rating=Subquery(avg), review_count=Coalesce(Subquery(count, output_field=IntegerField()), 0))


def approved_reviews(product):
    return product.reviews.filter(status=Review.APPROVED).select_related('user')


def rating_summary(product):
    data = product.reviews.filter(status=Review.APPROVED).aggregate(avg=Avg('rating'), count=Count('pk'))
    distribution = {star: 0 for star in range(5, 0, -1)}
    for row in product.reviews.filter(status=Review.APPROVED).values('rating').annotate(n=Count('pk')):
        distribution[row['rating']] = row['n']
    return {'average': data['avg'] or 0, 'count': data['count'], 'distribution': distribution}


def has_purchased(user, product):
    """True when the user has a non-cancelled order containing the product."""
    if not getattr(user, 'is_authenticated', False):
        return False
    return OrderItem.objects.filter(order__user=user, product=product).exclude(order__status='cancelled').exists()


def favorite_product_ids(user):
    if not getattr(user, 'is_authenticated', False):
        return set()
    return set(Favorite.objects.filter(user=user).values_list('product_id', flat=True))


def user_review(user, product):
    if not getattr(user, 'is_authenticated', False):
        return None
    return Review.objects.filter(user=user, product=product).first()
