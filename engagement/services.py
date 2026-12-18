"""Business rules for reviews, favorites and the comparison list."""
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.html import strip_tags

from products.models import Product
from products.services.errors import StoreError

from . import selectors
from .models import Favorite, Review


class ReviewError(StoreError):
    pass


def clean_text(value):
    """Strip any HTML and collapse whitespace.  Templates additionally auto-escape on output (defence in depth)."""
    return ' '.join(strip_tags(value or '').split())


class ReviewService:
    def submit(self, user, product, rating, title, body):
        if not user.is_authenticated:
            raise ReviewError('برای ثبت نظر ابتدا وارد حساب کاربری شوید.')
        verified = selectors.has_purchased(user, product)
        if getattr(settings, 'HELSIN_REVIEWS_REQUIRE_PURCHASE', False) and not verified:
            raise ReviewError('فقط خریداران این محصول می‌توانند نظر ثبت کنند.')
        body = clean_text(body)
        if len(body) < 10:
            raise ReviewError('متن نظر باید حداقل ۱۰ نویسه باشد.')
        try:
            with transaction.atomic():
                return Review.objects.create(
                    product=product, user=user, rating=int(rating), title=clean_text(title)[:100],
                    body=body[:1500], is_verified_purchase=verified, status=Review.PENDING)
        except IntegrityError:
            raise ReviewError('شما قبلاً برای این محصول نظر ثبت کرده‌اید.') from None

    def moderate(self, review, status, moderator):
        if status not in {Review.APPROVED, Review.REJECTED, Review.PENDING}:
            raise ReviewError('وضعیت نامعتبر است.')
        review.status = status
        review.moderated_by = moderator
        review.moderated_at = timezone.now()
        review.save(update_fields=['status', 'moderated_by', 'moderated_at'])
        return review


class FavoriteService:
    def toggle(self, user, product):
        """Add or remove; returns ``True`` when the product is now a favorite.  Never creates duplicates."""
        deleted, _ = Favorite.objects.filter(user=user, product=product).delete()
        if deleted:
            return False
        try:
            with transaction.atomic():
                Favorite.objects.create(user=user, product=product)
        except IntegrityError:
            pass                                    # concurrent double-click: already a favorite
        return True


class CompareList:
    """Session-based comparison list (works for guests), limited to ``HELSIN_MAX_COMPARE_ITEMS`` products."""
    KEY = 'compare'

    def __init__(self, session):
        self._session = session
        self.limit = settings.HELSIN_MAX_COMPARE_ITEMS

    def ids(self):
        raw = self._session.get(self.KEY, [])
        if not isinstance(raw, list):
            return []
        seen, clean = set(), []
        for value in raw:
            try:
                pk = int(value)
            except (TypeError, ValueError):
                continue
            if pk not in seen:
                seen.add(pk)
                clean.append(pk)
        return clean[:self.limit]

    def _save(self, ids):
        self._session[self.KEY] = ids
        self._session.modified = True

    def add(self, product_id):
        product = Product.objects.filter(pk=product_id, is_available=True).first()
        if product is None:
            raise StoreError('این محصول در دسترس نیست.')
        ids = self.ids()
        if product.pk in ids:
            return product
        if len(ids) >= self.limit:
            raise StoreError(f'حداکثر {self.limit} محصول را می‌توانید مقایسه کنید.')
        self._save(ids + [product.pk])
        return product

    def remove(self, product_id):
        self._save([i for i in self.ids() if i != int(product_id)])

    def clear(self):
        self._save([])
