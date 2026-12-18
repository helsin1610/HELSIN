from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from engagement.models import Favorite, Review
from engagement.selectors import has_purchased, rating_summary, with_rating_stats
from engagement.services import CompareList, FavoriteService, ReviewError, ReviewService
from products.models import Product
from products.services import ShippingDetails, build_order_service
from products.services.errors import StoreError
from tests.factories import clear_seed_catalog, make_product, make_user

DETAILS = ShippingDetails(full_name='مشتری', phone='09121234567', address='تهران، خیابان آزمایش ۱۰')


class ReviewTests(TestCase):
    def setUp(self):
        cache.clear()
        clear_seed_catalog()
        self.user, self.product = make_user(), make_product()
        self.service = ReviewService()

    def submit(self, user=None, rating=5, body='کیفیت خیلی خوب است و راضی هستم', title='عالی'):
        return self.service.submit(user or self.user, self.product, rating, title, body)

    def test_new_review_is_pending_and_not_public_until_approved(self):
        review = self.submit()
        self.assertEqual(review.status, Review.PENDING)
        self.assertEqual(rating_summary(self.product)['count'], 0)
        self.service.moderate(review, Review.APPROVED, make_user(staff=True))
        self.assertEqual(rating_summary(self.product)['count'], 1)
        self.assertIsNotNone(Review.objects.get().moderated_at)

    def test_average_rating_counts_only_approved(self):
        moderator = make_user(staff=True)
        for user, rating, status in ((self.user, 5, Review.APPROVED), (make_user(), 3, Review.APPROVED), (make_user(), 1, Review.REJECTED),
                                     (make_user(), 2, Review.PENDING)):
            review = self.submit(user, rating)
            self.service.moderate(review, status, moderator)
        summary = rating_summary(self.product)
        self.assertEqual((summary['count'], float(summary['average'])), (2, 4.0))
        annotated = with_rating_stats(Product.objects.filter(pk=self.product.pk)).get()
        self.assertEqual((float(annotated.avg_rating), annotated.review_count), (4.0, 2))

    def test_one_review_per_user_per_product(self):
        self.submit()
        with self.assertRaises(ReviewError):
            self.submit(rating=1)

    def test_rating_range_enforced(self):
        from django.db import transaction
        for bad in (0, 6, -1):
            with self.subTest(bad=bad), self.assertRaises(Exception):
                with transaction.atomic():
                    self.submit(make_user(), rating=bad)
        self.assertEqual(Review.objects.count(), 0)

    def test_html_is_stripped_and_text_collapsed(self):
        review = self.submit(body='  <script>alert(1)</script>سلام   <b>دنیا</b> متن طولانی  ', title='<img src=x onerror=1>عنوان')
        self.assertNotIn('<', review.body)
        self.assertNotIn('script>', review.body.replace('alert(1)', ''))
        self.assertNotIn('<', review.title)
        self.assertEqual(review.title, 'عنوان')

    def test_too_short_body_rejected(self):
        with self.assertRaises(ReviewError):
            self.submit(body='کوتاه')

    def test_verified_purchase_flag(self):
        self.assertFalse(self.submit().is_verified_purchase)
        buyer = make_user()
        order = build_order_service().place_order(buyer, [(self.product.pk, 1)], DETAILS).order
        self.assertTrue(has_purchased(buyer, self.product))
        self.assertTrue(self.submit(buyer).is_verified_purchase)
        build_order_service().cancel(order.pk, buyer)
        self.assertFalse(has_purchased(buyer, self.product))              # cancelled orders do not count

    @override_settings(HELSIN_REVIEWS_REQUIRE_PURCHASE=True)
    def test_purchase_can_be_required_by_policy(self):
        with self.assertRaises(ReviewError):
            self.submit()
        buyer = make_user()
        build_order_service().place_order(buyer, [(self.product.pk, 1)], DETAILS)
        self.assertEqual(self.submit(buyer).status, Review.PENDING)


class ReviewViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user, self.product = make_user(), make_product()

    def post(self, **data):
        payload = {'rating': '5', 'title': 'خوب', 'body': 'این محصول برای من عالی بود'}
        payload.update(data)
        return self.client.post(reverse('engagement:review_create', args=[self.product.pk]), payload, follow=True)

    def test_requires_login(self):
        response = self.client.post(reverse('engagement:review_create', args=[self.product.pk]), {'rating': 5})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Review.objects.count(), 0)

    def test_submit_then_hidden_until_approved(self):
        self.client.force_login(self.user)
        self.assertContains(self.post(), 'پس از تأیید')
        self.assertNotContains(self.client.get(self.product.get_absolute_url()), 'این محصول برای من عالی بود')
        Review.objects.update(status=Review.APPROVED)
        self.assertContains(self.client.get(self.product.get_absolute_url()), 'این محصول برای من عالی بود')

    def test_stored_xss_payload_is_neutralised_on_page(self):
        self.client.force_login(self.user)
        self.post(body='<script>alert("xss")</script> متن کافی برای ثبت نظر', title='<b>x</b>')
        Review.objects.update(status=Review.APPROVED)
        html = self.client.get(self.product.get_absolute_url()).content.decode()
        self.assertNotIn('<script>alert("xss")</script>', html)
        self.assertNotIn('alert("xss")', html)

    def test_invalid_input_rejected_with_message(self):
        self.client.force_login(self.user)
        for bad in ({'rating': '9'}, {'rating': ''}, {'body': 'کم'}, {'rating': 'abc'}):
            with self.subTest(bad=bad):
                self.post(**bad)
        self.assertEqual(Review.objects.count(), 0)

    def test_review_rate_limit(self):
        self.client.force_login(self.user)
        for _ in range(5):
            self.post(rating='9')
        response = self.post()
        self.assertContains(response, 'تعداد تلاش')
        self.assertEqual(Review.objects.count(), 0)

    def test_duplicate_review_reports_error(self):
        self.client.force_login(self.user)
        self.post()
        self.assertContains(self.post(), 'قبلاً')
        self.assertEqual(Review.objects.count(), 1)

    def test_staff_moderation_through_admin_action(self):
        self.client.force_login(self.user)
        self.post()
        staff = make_user(staff=True)
        self.client.force_login(staff)
        self.client.post('/admin/engagement/review/', {'action': 'approve_reviews', '_selected_action': [Review.objects.get().pk]})
        self.assertEqual(Review.objects.get().status, Review.APPROVED)
        self.assertEqual(Review.objects.get().moderated_by, staff)

    def test_customer_cannot_use_moderation(self):
        self.client.force_login(self.user)
        self.post()
        self.client.force_login(make_user())
        response = self.client.post('/admin/engagement/review/', {'action': 'approve_reviews', '_selected_action': [Review.objects.get().pk]})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Review.objects.get().status, Review.PENDING)


class FavoriteTests(TestCase):
    def setUp(self):
        self.user, self.product = make_user(), make_product()

    def test_toggle_adds_and_removes_without_duplicates(self):
        service = FavoriteService()
        self.assertTrue(service.toggle(self.user, self.product))
        self.assertEqual(Favorite.objects.count(), 1)
        self.assertFalse(service.toggle(self.user, self.product))
        self.assertEqual(Favorite.objects.count(), 0)

    def test_unique_constraint_blocks_duplicates(self):
        from django.db import IntegrityError, transaction
        Favorite.objects.create(user=self.user, product=self.product)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Favorite.objects.create(user=self.user, product=self.product)

    def test_views_require_login_and_are_private(self):
        url = reverse('engagement:favorite_toggle', args=[self.product.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(Favorite.objects.count(), 0)
        self.client.force_login(self.user)
        self.client.post(url)
        self.assertContains(self.client.get(reverse('engagement:favorites')), self.product.name)
        other = make_user()
        self.client.force_login(other)
        self.assertNotContains(self.client.get(reverse('engagement:favorites')), self.product.name)

    def test_toggle_is_post_only_and_inactive_products_404(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('engagement:favorite_toggle', args=[self.product.pk])).status_code, 405)
        hidden = make_product(is_available=False)
        self.assertEqual(self.client.post(reverse('engagement:favorite_toggle', args=[hidden.pk])).status_code, 404)

    def test_redirect_target_is_validated(self):
        self.client.force_login(self.user)
        url = reverse('engagement:favorite_toggle', args=[self.product.pk])
        self.assertEqual(self.client.post(url, {'next': 'https://evil.example/'}).url, self.product.get_absolute_url())
        self.assertEqual(self.client.post(url, {'next': '/products/'}).url, '/products/')

    def test_heart_state_is_shown_on_cards(self):
        self.client.force_login(self.user)
        FavoriteService().toggle(self.user, self.product)
        self.assertContains(self.client.get(reverse('products:catalog')), 'aria-pressed="true"')


class CompareTests(TestCase):
    def setUp(self):
        clear_seed_catalog()
        self.products = [make_product(price=100000 * (i + 1), specifications={'حجم': f'{30 * (i + 1)} میلی‌لیتر'}) for i in range(5)]

    def test_limit_of_four_and_no_duplicates(self):
        compare = CompareList(type('S', (dict,), {'modified': False})())
        for product in self.products[:4]:
            compare.add(product.pk)
        compare.add(self.products[0].pk)                                   # duplicate: ignored
        self.assertEqual(len(compare.ids()), 4)
        with self.assertRaises(StoreError):
            compare.add(self.products[4].pk)
        compare.remove(self.products[0].pk)
        compare.add(self.products[4].pk)
        self.assertEqual(len(compare.ids()), 4)

    def test_guest_can_compare_and_page_shows_price_brand_stock_specs(self):
        for product in self.products[:3]:
            self.client.post(reverse('engagement:compare_add', args=[product.pk]))
        response = self.client.get(reverse('engagement:compare'))
        self.assertEqual(len(response.context['products']), 3)
        html = response.content.decode()
        for expected in ('۱۰۰٬۰۰۰', '۲۰۰٬۰۰۰', '۳۰۰٬۰۰۰', 'حجم', 'موجود'):
            self.assertIn(expected, html)

    def test_fifth_product_is_rejected_with_message(self):
        for product in self.products[:4]:
            self.client.post(reverse('engagement:compare_add', args=[product.pk]))
        response = self.client.post(reverse('engagement:compare_add', args=[self.products[4].pk]), follow=True)
        self.assertContains(response, 'حداکثر')
        self.assertEqual(len(self.client.session['compare']), 4)

    def test_remove_and_clear(self):
        for product in self.products[:2]:
            self.client.post(reverse('engagement:compare_add', args=[product.pk]))
        self.client.post(reverse('engagement:compare_remove', args=[self.products[0].pk]))
        self.assertEqual(self.client.session['compare'], [self.products[1].pk])
        self.client.post(reverse('engagement:compare_clear'))
        self.assertEqual(self.client.session['compare'], [])

    def test_tampered_session_is_sanitised(self):
        session = self.client.session
        session['compare'] = ['x', None, self.products[0].pk, self.products[0].pk, -1, 10 ** 12]
        session.save()
        ids = CompareList(self.client.session).ids()
        self.assertEqual(ids[0], self.products[0].pk)
        self.assertEqual(self.client.get(reverse('engagement:compare')).status_code, 200)

    def test_inactive_products_cannot_be_added(self):
        hidden = make_product(is_available=False)
        response = self.client.post(reverse('engagement:compare_add', args=[hidden.pk]), follow=True)
        self.assertContains(response, 'در دسترس نیست')
