"""N+1 guard: the number of SQL queries must not grow with the number of rows shown."""
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from engagement.models import Review
from products.services import ShippingDetails, build_order_service
from tests.factories import clear_seed_catalog, make_brand, make_category, make_product, make_user

DETAILS = ShippingDetails(full_name='مشتری', phone='09121234567', address='تهران، خیابان آزمایش ۱۰')


def count_queries(callable_):
    with CaptureQueriesContext(connection) as ctx:
        callable_()
    return len(ctx)


class QueryCountTests(TestCase):
    def setUp(self):
        clear_seed_catalog()
        self.category = make_category()
        self.brands = [make_brand() for _ in range(3)]

    def add_products(self, n):
        for i in range(n):
            product = make_product(category=self.category, brand=self.brands[i % 3], specifications={'حجم': str(i)})
            Review.objects.create(product=product, user=make_user(), rating=4, body='متن نظر کافی است', status='approved')

    def test_catalog_queries_do_not_grow_with_products(self):
        self.add_products(2)
        few = count_queries(lambda: self.client.get(reverse('products:catalog')))
        self.add_products(10)
        many = count_queries(lambda: self.client.get(reverse('products:catalog')))
        self.assertEqual(few, many, f'catalog issues {few} queries for 2 products but {many} for 12')

    def test_catalog_for_logged_in_user_is_also_constant(self):
        user = make_user()
        self.client.force_login(user)
        self.add_products(2)
        few = count_queries(lambda: self.client.get(reverse('products:catalog')))
        self.add_products(10)
        many = count_queries(lambda: self.client.get(reverse('products:catalog')))
        self.assertEqual(few, many)

    def test_cart_queries_do_not_grow_with_lines(self):
        self.add_products(1)
        first = make_product(category=self.category)
        self.client.post(reverse('products:cart_add', args=[first.pk]))
        few = count_queries(lambda: self.client.get(reverse('products:cart')))
        for _ in range(8):
            product = make_product(category=self.category, brand=self.brands[0])
            self.client.post(reverse('products:cart_add', args=[product.pk]))
        many = count_queries(lambda: self.client.get(reverse('products:cart')))
        self.assertEqual(few, many)

    def test_my_orders_queries_are_constant(self):
        user = make_user()
        product = make_product(stock=100)
        self.client.force_login(user)
        build_order_service().place_order(user, [(product.pk, 1)], DETAILS)
        few = count_queries(lambda: self.client.get(reverse('products:my_orders')))
        for _ in range(6):
            build_order_service().place_order(user, [(product.pk, 1)], DETAILS)
        many = count_queries(lambda: self.client.get(reverse('products:my_orders')))
        self.assertEqual(few, many)

    def test_api_product_list_is_constant(self):
        api = APIClient()
        self.add_products(2)
        few = count_queries(lambda: api.get('/api/v1/products/'))
        self.add_products(10)
        many = count_queries(lambda: api.get('/api/v1/products/'))
        self.assertEqual(few, many)

    def test_api_orders_are_constant(self):
        user = make_user()
        product = make_product(stock=100)
        api = APIClient()
        api.force_authenticate(user)
        build_order_service().place_order(user, [(product.pk, 1)], DETAILS)
        few = count_queries(lambda: api.get('/api/v1/orders/'))
        for _ in range(5):
            build_order_service().place_order(user, [(product.pk, 2)], DETAILS)
        many = count_queries(lambda: api.get('/api/v1/orders/'))
        self.assertEqual(few, many)

    def test_dashboard_is_bounded(self):
        staff = make_user(staff=True)
        self.client.force_login(staff)
        product = make_product(stock=100)
        for _ in range(3):
            build_order_service().place_order(make_user(), [(product.pk, 1)], DETAILS)
        few = count_queries(lambda: self.client.get(reverse('dashboard:home')))
        for _ in range(8):
            build_order_service().place_order(make_user(), [(product.pk, 1)], DETAILS)
        many = count_queries(lambda: self.client.get(reverse('dashboard:home')))
        self.assertEqual(few, many)
        self.assertLess(many, 40)
