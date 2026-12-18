import json

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from engagement.models import Favorite, Review
from products.services import ShippingDetails, build_order_service
from tests.factories import clear_seed_catalog, make_brand, make_category, make_product, make_user

DETAILS = ShippingDetails(full_name='مشتری', phone='09121234567', address='تهران، خیابان آزمایش ۱۰')


class ApiTestCase(TestCase):
    def setUp(self):
        cache.clear()
        clear_seed_catalog()
        self.api = APIClient()
        self.skin = make_category('مراقبت پوست', 'skin-api')
        self.brand = make_brand('کالیستا', 'callista-api')
        self.serum = make_product(name='سرم درخشان', price=650000, category=self.skin, brand=self.brand, stock=4,
                                  specifications={'حجم': '30'}, sku='API-1')
        self.cream = make_product(name='کرم شب', price=300000, category=self.skin, stock=0)
        self.hidden = make_product(name='مخفی', is_available=False, category=self.skin)

    def login(self, user=None):
        user = user or make_user()
        self.api.force_authenticate(user)
        return user


class ProductApiTests(ApiTestCase):
    def test_list_is_public_paginated_and_hides_inactive(self):
        response = self.api.get('/api/v1/products/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['count'], 2)
        self.assertEqual({p['name'] for p in data['results']}, {'سرم درخشان', 'کرم شب'})
        serum = next(p for p in data['results'] if p['slug'] == self.serum.slug)
        self.assertEqual((serum['price'], serum['in_stock'], serum['brand'], serum['category']), (650000, True, 'کالیستا', 'مراقبت پوست'))
        self.assertNotIn('description', serum)

    def test_page_size_and_navigation(self):
        for _ in range(15):
            make_product(category=self.skin)
        data = self.api.get('/api/v1/products/').json()
        self.assertEqual((len(data['results']), data['count']), (12, 17))
        self.assertIsNotNone(data['next'])
        self.assertEqual(len(self.api.get('/api/v1/products/?page=2').json()['results']), 5)
        self.assertEqual(self.api.get('/api/v1/products/?page=99').status_code, 404)

    def test_filters_search_and_sort(self):
        get = lambda q: [p['name'] for p in self.api.get('/api/v1/products/' + q).json()['results']]
        self.assertEqual(get('?q=ويتامين'), [])
        self.assertEqual(get('?q=سرم'), ['سرم درخشان'])
        self.assertEqual(get('?brand=callista-api'), ['سرم درخشان'])
        self.assertEqual(get('?availability=in_stock'), ['سرم درخشان'])
        self.assertEqual(get('?max_price=400000'), ['کرم شب'])
        self.assertEqual(get('?sort=price_low'), ['کرم شب', 'سرم درخشان'])

    def test_invalid_filters_return_400_with_field_errors(self):
        response = self.api.get('/api/v1/products/?min_price=abc&sort=hack')
        self.assertEqual(response.status_code, 400)
        self.assertIn('min_price', response.json())
        self.assertIn('sort', response.json())

    def test_detail_by_slug_includes_specs_and_hides_inactive(self):
        detail = self.api.get(f'/api/v1/products/{self.serum.slug}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['specifications'], {'حجم': '30'})
        self.assertEqual(detail.json()['sku'], 'API-1')
        self.assertEqual(self.api.get(f'/api/v1/products/{self.hidden.slug}/').status_code, 404)

    def test_categories_and_brands(self):
        self.assertEqual([c['slug'] for c in self.api.get('/api/v1/categories/').json()], ['skin-api'])
        self.assertEqual(self.api.get('/api/v1/brands/').json()[0]['name'], 'کالیستا')

    def test_api_is_read_only_for_catalog(self):
        self.login(make_user(staff=True))
        for method in ('post', 'put', 'patch', 'delete'):
            with self.subTest(method=method):
                response = getattr(self.api, method)(f'/api/v1/products/{self.serum.slug}/', {}, format='json')
                self.assertEqual(response.status_code, 405)
        self.assertEqual(self.api.post('/api/v1/products/', {'name': 'x'}, format='json').status_code, 405)

    def test_no_sensitive_fields_leak(self):
        text = json.dumps(self.api.get(f'/api/v1/products/{self.serum.slug}/').json())
        for field in ('search_text', 'is_available', 'created_at', 'password'):
            self.assertNotIn(field, text)


class ReviewApiTests(ApiTestCase):
    url = property(lambda self: f'/api/v1/products/{self.serum.slug}/reviews/')

    def test_anonymous_can_read_approved_only_but_not_write(self):
        user = make_user()
        Review.objects.create(product=self.serum, user=user, rating=5, body='عالی بود و پیشنهاد می‌کنم', status='approved')
        Review.objects.create(product=self.serum, user=make_user(), rating=1, body='بد بود خیلی بد', status='pending')
        data = self.api.get(self.url).json()
        self.assertEqual(data['count'], 1)
        self.assertEqual(data['results'][0]['user'], user.username)
        self.assertEqual(self.api.post(self.url, {'rating': 5, 'body': 'کافی است این متن'}, format='json').status_code, 403)

    def test_create_validates_and_starts_pending(self):
        self.login()
        for bad in ({'rating': 6, 'body': 'متن کافی برای نظر'}, {'rating': 0, 'body': 'متن کافی برای نظر'},
                    {'rating': 3, 'body': 'کم'}, {'body': 'متن کافی برای نظر'}, {'rating': 'x', 'body': 'متن کافی برای نظر'}):
            self.assertEqual(self.api.post(self.url, bad, format='json').status_code, 400, bad)
        ok = self.api.post(self.url, {'rating': 4, 'title': '<b>خوب</b>', 'body': '<script>x</script> محصول خوبی است'}, format='json')
        self.assertEqual(ok.status_code, 201)
        review = Review.objects.get()
        self.assertEqual(review.status, 'pending')
        self.assertNotIn('<', review.body + review.title)
        dup = self.api.post(self.url, {'rating': 4, 'body': 'دوباره نظر می‌دهم برای محصول'}, format='json')
        self.assertEqual(dup.status_code, 400)


class FavoriteApiTests(ApiTestCase):
    def test_requires_authentication(self):
        self.assertIn(self.api.get('/api/v1/favorites/').status_code, (401, 403))
        self.assertIn(self.api.post('/api/v1/favorites/', {'product_id': self.serum.pk}, format='json').status_code, (401, 403))

    def test_add_list_remove_without_duplicates(self):
        user = self.login()
        for _ in range(2):
            self.assertEqual(self.api.post('/api/v1/favorites/', {'product_id': self.serum.pk}, format='json').status_code, 201)
        self.assertEqual(Favorite.objects.filter(user=user).count(), 1)
        listing = self.api.get('/api/v1/favorites/').json()
        self.assertEqual([p['id'] for p in listing['results']], [self.serum.pk])
        self.assertEqual(self.api.delete(f'/api/v1/favorites/{self.serum.pk}/').status_code, 204)
        self.assertEqual(Favorite.objects.count(), 0)

    def test_users_only_see_and_delete_their_own(self):
        owner = self.login()
        self.api.post('/api/v1/favorites/', {'product_id': self.serum.pk}, format='json')
        self.login(make_user())
        self.assertEqual(self.api.get('/api/v1/favorites/').json()['count'], 0)
        self.api.delete(f'/api/v1/favorites/{self.serum.pk}/')
        self.assertEqual(Favorite.objects.filter(user=owner).count(), 1)

    def test_invalid_product(self):
        self.login()
        self.assertEqual(self.api.post('/api/v1/favorites/', {'product_id': self.hidden.pk}, format='json').status_code, 404)
        self.assertEqual(self.api.post('/api/v1/favorites/', {'product_id': 'x'}, format='json').status_code, 400)


class OrderApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.owner, self.other = make_user('owner'), make_user('other')
        self.order = build_order_service().place_order(self.owner, [(self.serum.pk, 2)], DETAILS).order

    def test_requires_authentication(self):
        self.assertIn(self.api.get('/api/v1/orders/').status_code, (401, 403))
        self.assertIn(self.api.get(f'/api/v1/orders/{self.order.pk}/').status_code, (401, 403))

    def test_owner_sees_order_with_items_and_history(self):
        self.api.force_authenticate(self.owner)
        listing = self.api.get('/api/v1/orders/').json()
        self.assertEqual(listing['count'], 1)
        detail = self.api.get(f'/api/v1/orders/{self.order.pk}/').json()
        self.assertEqual((detail['order_number'], detail['subtotal'], detail['total_price'], detail['status']),
                         (self.order.order_number, 1300000, 1360000, 'pending'))
        self.assertEqual(detail['items'][0]['unit_price'], 650000)
        self.assertEqual(detail['status_history'][0]['to_status'], 'pending')
        self.assertNotIn('09121234567', json.dumps(detail))                     # contact details are not in the API payload

    def test_other_users_order_is_404_not_403(self):
        self.api.force_authenticate(self.other)
        self.assertEqual(self.api.get(f'/api/v1/orders/{self.order.pk}/').status_code, 404)
        self.assertEqual(self.api.get('/api/v1/orders/').json()['count'], 0)

    def test_orders_are_read_only(self):
        self.api.force_authenticate(self.owner)
        for method in ('post', 'put', 'patch', 'delete'):
            url = '/api/v1/orders/' if method == 'post' else f'/api/v1/orders/{self.order.pk}/'
            self.assertEqual(getattr(self.api, method)(url, {'status': 'completed'}, format='json').status_code, 405)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'pending')


class AgentApiTests(ApiTestCase):
    def test_chat_endpoint_returns_catalog_grounded_answer(self):
        response = self.api.post('/api/v1/agent/chat/', {'message': 'سرم پیشنهاد بده'}, format='json')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['mode'], 'demo')
        self.assertEqual([p['id'] for p in data['products']], [self.serum.pk])
        self.assertIn('۶۵۰٬۰۰۰', data['reply'])

    def test_validation_and_throttling(self):
        self.assertEqual(self.api.post('/api/v1/agent/chat/', {}, format='json').status_code, 400)
        self.assertEqual(self.api.post('/api/v1/agent/chat/', {'message': 'x' * 3000}, format='json').status_code, 400)
        self.assertEqual(self.api.post('/api/v1/agent/chat/', {'message': 'x' * 501}, format='json').status_code, 400)
        cache.clear()
        statuses = [self.api.post('/api/v1/agent/chat/', {'message': 'سلام'}, format='json').status_code for _ in range(22)]
        self.assertEqual(statuses.count(429), 2)

    def test_order_data_requires_authentication_here_too(self):
        order = build_order_service().place_order(make_user('o1'), [(self.serum.pk, 1)], DETAILS).order
        reply = self.api.post('/api/v1/agent/chat/', {'message': 'وضعیت سفارش من'}, format='json').json()['reply']
        self.assertNotIn(order.order_number, reply)
