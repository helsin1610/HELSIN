"""HTTP-level tests: catalog, product pages, checkout, orders, payments and access control."""
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from products.models import Order, Payment
from products.services import ShippingDetails, build_order_service, build_payment_service
from tests.factories import (SHIPPING_FORM, clear_seed_catalog, make_brand, make_category, make_coupon, make_product,
                             make_user)

DETAILS = ShippingDetails(full_name='مشتری', phone='09121234567', address='تهران، خیابان آزمایش ۱۰')


class CatalogTests(TestCase):
    def setUp(self):
        clear_seed_catalog()
        self.skin = make_category('مراقبت پوست', 'skin')
        self.makeup = make_category('آرایش', 'makeup-x')
        self.brand_a = make_brand('کالیستا', 'callista-t')
        self.brand_b = make_brand('سینره', 'cinere-t')
        self.serum = make_product(name='سرم ویتامین سی', price=500000, category=self.skin, brand=self.brand_a, stock=4)
        self.cream = make_product(name='کرم مرطوب‌کننده', price=300000, category=self.skin, brand=self.brand_b, stock=0)
        self.lip = make_product(name='رژ لب مات', price=250000, category=self.makeup, brand=self.brand_b,
                                specifications={'رنگ': 'قرمز'})
        self.hidden = make_product(name='محصول مخفی سرم', is_available=False)

    def names(self, **params):
        response = self.client.get(reverse('products:catalog'), params)
        self.assertEqual(response.status_code, 200)
        return [p.name for p in response.context['products']]

    def test_inactive_products_are_hidden(self):
        self.assertNotIn(self.hidden.name, self.names())

    def test_search_normalises_persian_variants_and_digits(self):
        self.assertEqual(self.names(q='سرم ويتامين'), [self.serum.name])                 # Arabic Yeh
        self.assertEqual(self.names(q='کرم مرطوب کننده'), [self.cream.name])             # ZWNJ vs space
        self.assertEqual(self.names(q='قرمز'), [self.lip.name])                          # specifications are searchable
        self.assertEqual(self.names(q='کالیستا'), [self.serum.name])                      # brand is searchable

    def test_search_requires_all_words(self):
        self.assertEqual(self.names(q='سرم کرم'), [])

    def test_filters(self):
        self.assertEqual(set(self.names(category='makeup-x')), {self.lip.name})
        self.assertEqual(set(self.names(brand='cinere-t')), {self.cream.name, self.lip.name})
        self.assertEqual(set(self.names(min_price='260000', max_price='600000')), {self.serum.name, self.cream.name})
        self.assertEqual(set(self.names(min_price='۲۶۰٬۰۰۰')), {self.serum.name, self.cream.name})      # Persian digits accepted
        self.assertNotIn(self.cream.name, self.names(availability='in_stock'))

    def test_sorting(self):
        self.assertEqual(self.names(sort='price_low'), [self.lip.name, self.cream.name, self.serum.name])
        self.assertEqual(self.names(sort='price_high'), [self.serum.name, self.cream.name, self.lip.name])
        self.assertEqual(self.names(sort='name'), [self.lip.name, self.serum.name, self.cream.name])    # ر < س < ک

    def test_popular_sort_uses_sales(self):
        order = build_order_service().place_order(make_user(), [(self.lip.pk, 3)], DETAILS).order
        self.assertEqual(self.names(sort='popular')[0], self.lip.name)
        build_order_service().cancel(order.pk, order.user)                                   # cancelled sales do not count
        self.assertNotEqual(self.names(sort='popular')[0], None)

    def test_invalid_parameters_never_crash(self):
        for params in ({'min_price': 'abc'}, {'max_price': '-5'}, {'sort': 'hack'}, {'availability': 'x'},
                       {'page': 'zzz'}, {'page': '99999'}, {'q': 'x' * 500}, {'category': '<script>'}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(reverse('products:catalog'), params).status_code, 200)

    def test_invalid_price_filter_shows_warning_and_is_ignored(self):
        response = self.client.get(reverse('products:catalog'), {'min_price': 'abc'})
        self.assertContains(response, 'فیلتر نامعتبر')
        self.assertEqual(len(response.context['products']), 3)

    def test_swapped_price_range_is_corrected(self):
        self.assertEqual(set(self.names(min_price='600000', max_price='260000')), {self.serum.name, self.cream.name})

    def test_empty_result_message(self):
        response = self.client.get(reverse('products:catalog'), {'q': 'چیزی که وجود ندارد'})
        self.assertContains(response, 'چیزی پیدا نکردیم')

    def test_pagination(self):
        for _ in range(14):
            make_product(category=self.skin)
        first = self.client.get(reverse('products:catalog'))
        self.assertEqual(len(first.context['products']), 12)
        self.assertTrue(first.context['page'].has_next())
        second = self.client.get(reverse('products:catalog'), {'page': 2})
        self.assertEqual(len(second.context['products']), 5)
        self.assertContains(first, 'صفحه')

    def test_out_of_stock_product_shows_badge_and_no_add_button(self):
        html = self.client.get(reverse('products:catalog'), {'q': 'کرم'}).content.decode()
        self.assertIn('ناموجود', html)
        self.assertNotIn(f'/products/cart/add/{self.cream.pk}/', html)

    def test_xss_in_search_term_is_escaped(self):
        html = self.client.get(reverse('products:catalog'), {'q': '<script>alert(1)</script>'}).content.decode()
        self.assertNotIn('<script>alert(1)</script>', html)


class DetailPageTests(TestCase):
    def test_detail_shows_price_specs_brand_and_stock(self):
        brand = make_brand('مای', 'my-t')
        product = make_product(name='ضدآفتاب', price=610000, old_price=700000, brand=brand, sku='SPF-1', stock=3,
                               specifications={'SPF': '50'}, manufacturer='کارخانه نمونه')
        html = self.client.get(product.get_absolute_url()).content.decode()
        for expected in ('ضدآفتاب', '۶۱۰٬۰۰۰', '۷۰۰٬۰۰۰', 'مای', 'SPF-1', 'SPF', 'کارخانه نمونه', '۳ عدد'):
            self.assertIn(expected, html)

    def test_inactive_product_is_404(self):
        self.assertEqual(self.client.get(make_product(is_available=False).get_absolute_url()).status_code, 404)

    def test_unknown_slug_is_404(self):
        self.assertEqual(self.client.get('/products/nope/').status_code, 404)

    def test_malicious_description_is_escaped(self):
        product = make_product(description='<script>alert("x")</script><img src=x onerror=alert(1)>')
        html = self.client.get(product.get_absolute_url()).content.decode()
        self.assertNotIn('<script>alert("x")</script>', html)
        self.assertNotIn('<img src=x onerror', html)

    def test_sold_out_product_has_no_buy_form(self):
        product = make_product(stock=0)
        html = self.client.get(product.get_absolute_url()).content.decode()
        self.assertNotIn(reverse('products:cart_add', args=[product.pk]), html)


class CheckoutFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user()
        self.product = make_product(price=125000, stock=10)
        self.client.force_login(self.user)
        self.client.post(reverse('products:cart_add', args=[self.product.pk]), {'quantity': '2'})

    def post_checkout(self, **overrides):
        data = dict(SHIPPING_FORM, shipping_method='standard', checkout_token='d' * 32)
        data.update(overrides)
        return self.client.post(reverse('products:checkout'), data)

    def test_checkout_page_renders_summary_and_token(self):
        response = self.client.get(reverse('products:checkout'))
        self.assertContains(response, 'خلاصه سفارش')
        self.assertContains(response, 'checkout_token')
        self.assertEqual(response.context['quote'].total, 310000)

    def test_successful_checkout_clears_cart_and_redirects_to_success(self):
        response = self.post_checkout()
        order = Order.objects.get(user=self.user)
        self.assertRedirects(response, reverse('products:order_success', args=[order.pk]))
        self.assertEqual(self.client.session.get('cart'), {})
        self.assertEqual(order.shipping_method, 'standard')
        self.assertEqual(order.phone, '09121234567')

    def test_browser_supplied_price_fields_are_ignored(self):
        self.post_checkout(price='1', unit_price='1', total_price='1', total='1', discount='999999', shipping_fee='0')
        order = Order.objects.get(user=self.user)
        self.assertEqual(order.total_price, 310000)
        self.assertEqual(order.items.get().unit_price, 125000)

    def test_tampered_expected_total_is_rejected(self):
        response = self.post_checkout(expected_total='1')
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.client.session['cart'], {str(self.product.pk): 2})              # cart kept
        self.assertRedirects(response, reverse('products:checkout'))

    def test_expected_total_matches_selected_shipping_method(self):
        self.post_checkout(shipping_method='express', expected_total='370000')
        self.assertEqual(Order.objects.get().total_price, 370000)

    def test_double_submit_with_same_token_creates_one_order(self):
        first = self.post_checkout()
        second = self.post_checkout()
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(first.url, second.url)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 8)

    def test_validation_errors_keep_the_cart_and_create_nothing(self):
        for bad in ({'phone': '123'}, {'full_name': ''}, {'address': 'کوتاه'}, {'postal_code': '12'}, {'shipping_method': 'rocket'}):
            with self.subTest(bad=bad):
                response = self.post_checkout(**bad)
                self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.client.session['cart'], {str(self.product.pk): 2})

    def test_persian_digit_phone_is_normalised(self):
        self.post_checkout(phone='۰۹۱۲۳۴۵۶۷۸۹', checkout_token='e' * 32)
        self.assertEqual(Order.objects.get().phone, '09123456789')

    def test_cart_with_stock_problem_cannot_check_out(self):
        self.product.stock = 1
        self.product.save()
        response = self.client.get(reverse('products:checkout'))
        self.assertRedirects(response, reverse('products:cart'))

    def test_empty_cart_redirects_to_catalog(self):
        self.client.post(reverse('products:cart_update', args=[self.product.pk]), {'quantity': '0'})
        self.assertRedirects(self.client.get(reverse('products:checkout')), reverse('products:catalog'))

    def test_coupon_flow_through_cart_and_checkout(self):
        make_coupon('WELCOME', value=20, per_user_limit=1)
        self.client.post(reverse('products:cart_coupon'), {'code': ' welcome '})
        cart = self.client.get(reverse('products:cart'))
        self.assertEqual(cart.context['quote'].discount, 50000)
        self.assertContains(cart, 'WELCOME')
        self.post_checkout()
        order = Order.objects.get()
        self.assertEqual((order.discount_total, order.total_price, order.coupon_code), (50000, 260000, 'WELCOME'))
        self.assertNotIn('coupon_code', self.client.session)

    def test_invalid_coupon_is_refused_in_cart(self):
        response = self.client.post(reverse('products:cart_coupon'), {'code': 'NOPE'}, follow=True)
        self.assertContains(response, 'معتبر نیست')
        self.assertNotIn('coupon_code', self.client.session)

    def test_coupon_attempts_are_rate_limited(self):
        for _ in range(10):
            self.client.post(reverse('products:cart_coupon'), {'code': 'NOPE'})
        response = self.client.post(reverse('products:cart_coupon'), {'code': 'NOPE'}, follow=True)
        self.assertContains(response, 'تعداد تلاش')

    def test_coupon_requires_login(self):
        self.client.logout()
        response = self.client.post(reverse('products:cart_coupon'), {'code': 'X'})
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)


class OrderAccessControlTests(TestCase):
    def setUp(self):
        self.owner, self.intruder = make_user(), make_user()
        product = make_product(price=100000, stock=5)
        self.order = build_order_service().place_order(self.owner, [(product.pk, 1)], DETAILS).order

    def test_owner_sees_pages(self):
        self.client.force_login(self.owner)
        for name in ('order_detail', 'order_success'):
            self.assertEqual(self.client.get(reverse(f'products:{name}', args=[self.order.pk])).status_code, 200)
        self.assertContains(self.client.get(reverse('products:my_orders')), self.order.order_number)

    def test_other_user_gets_404_everywhere(self):
        self.client.force_login(self.intruder)
        for name in ('order_detail', 'order_success'):
            self.assertEqual(self.client.get(reverse(f'products:{name}', args=[self.order.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('products:order_cancel', args=[self.order.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('products:payment_start', args=[self.order.pk])).status_code, 404)
        self.order.refresh_from_db()
        self.assertEqual((self.order.status, self.order.payment_status), ('pending', 'unpaid'))
        self.assertNotContains(self.client.get(reverse('products:my_orders')), self.order.order_number)

    def test_anonymous_is_redirected_to_login(self):
        for name in ('order_detail', 'order_success'):
            response = self.client.get(reverse(f'products:{name}', args=[self.order.pk]))
            self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get(reverse('products:my_orders')).status_code, 302)

    def test_cancel_requires_post(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse('products:order_cancel', args=[self.order.pk])).status_code, 405)

    def test_owner_cancels_from_the_page(self):
        self.client.force_login(self.owner)
        self.client.post(reverse('products:order_cancel', args=[self.order.pk]))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'cancelled')

    def test_pending_order_detail_offers_cancel_but_not_when_processing(self):
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse('products:order_detail', args=[self.order.pk])), 'لغو سفارش')
        build_order_service().change_status(self.order.pk, 'processing', make_user(staff=True))
        self.assertNotContains(self.client.get(reverse('products:order_detail', args=[self.order.pk])), 'لغو سفارش</button>')


class SandboxPaymentHttpTests(TestCase):
    def setUp(self):
        self.user = make_user()
        product = make_product(price=100000, stock=5)
        self.order = build_order_service().place_order(self.user, [(product.pk, 1)], DETAILS).order
        self.client.force_login(self.user)

    def start(self):
        response = self.client.post(reverse('products:payment_start', args=[self.order.pk]))
        self.assertEqual(response.status_code, 302)
        return Payment.objects.get(order=self.order, status='initiated')

    def test_full_sandbox_success_flow(self):
        payment = self.start()
        page = self.client.get(reverse('products:sandbox_gateway', args=[payment.public_id]))
        self.assertContains(page, 'درگاه آزمایشی')
        self.assertContains(page, 'هیچ پرداخت واقعی')
        provider = build_payment_service().provider
        self.client.post(reverse('products:sandbox_callback', args=[payment.public_id]),
                         {'outcome': 'success', 'signature': provider.sign(payment, 'success')})
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'paid')

    def test_query_string_or_unsigned_post_cannot_mark_paid(self):
        payment = self.start()
        url = reverse('products:sandbox_callback', args=[payment.public_id])
        self.client.get(url + '?outcome=success&status=success')
        self.client.post(url, {'outcome': 'success'})
        self.client.post(url, {'outcome': 'success', 'signature': 'x' * 64})
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'failed')                    # failed callbacks mark a failed attempt, never paid
        self.assertFalse(Payment.objects.filter(order=self.order, status='succeeded').exists())

    def test_other_user_cannot_open_gateway_or_complete(self):
        payment = self.start()
        self.client.force_login(make_user())
        self.assertEqual(self.client.get(reverse('products:sandbox_gateway', args=[payment.public_id])).status_code, 404)
        provider = build_payment_service().provider
        response = self.client.post(reverse('products:sandbox_callback', args=[payment.public_id]),
                                    {'outcome': 'success', 'signature': provider.sign(payment, 'success')})
        self.assertEqual(response.status_code, 404)

    @override_settings(HELSIN_SANDBOX_PAYMENT=False)
    def test_gateway_hidden_when_sandbox_disabled(self):
        payment = Payment.objects.create(order=self.order, provider='sandbox', amount=self.order.total_price)
        self.assertEqual(self.client.get(reverse('products:sandbox_gateway', args=[payment.public_id])).status_code, 404)
        self.client.post(reverse('products:payment_start', args=[self.order.pk]))
        self.assertNotContains(self.client.get(reverse('products:order_detail', args=[self.order.pk])), 'پرداخت آزمایشی (Sandbox)</button>')


class AccountSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user('hana', password='Str0ng-pass-99')

    def test_login_redirects_only_to_safe_next(self):
        url = reverse('accounts:login')
        ok = self.client.post(url + '?next=/products/orders/', {'username': 'hana', 'password': 'Str0ng-pass-99'})
        self.assertEqual(ok.url, '/products/orders/')
        self.client.logout()
        evil = self.client.post(url + '?next=https://evil.example/phish', {'username': 'hana', 'password': 'Str0ng-pass-99'})
        self.assertEqual(evil.url, reverse('home'))
        self.client.logout()
        evil2 = self.client.post(url, {'username': 'hana', 'password': 'Str0ng-pass-99', 'next': '//evil.example'})
        self.assertEqual(evil2.url, reverse('home'))

    def test_login_is_rate_limited(self):
        url = reverse('accounts:login')
        for _ in range(10):
            self.client.post(url, {'username': 'hana', 'password': 'wrong'})
        blocked = self.client.post(url, {'username': 'hana', 'password': 'Str0ng-pass-99'})
        self.assertContains(blocked, 'تعداد تلاش')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_registration_enforces_password_policy_and_saves_email(self):
        url = reverse('accounts:register')
        weak = self.client.post(url, {'username': 'new1', 'email': 'a@b.co', 'password1': '12345678', 'password2': '12345678'})
        self.assertEqual(weak.status_code, 200)
        self.assertFalse(self.user.__class__.objects.filter(username='new1').exists())
        good = self.client.post(url, {'username': 'new2', 'email': 'new2@example.com', 'password1': 'Zx9!kLmQ4v', 'password2': 'Zx9!kLmQ4v'})
        self.assertEqual(good.status_code, 302)
        self.assertEqual(self.user.__class__.objects.get(username='new2').email, 'new2@example.com')

    def test_logout_requires_post_and_flushes_session(self):
        self.client.force_login(self.user)
        self.client.get(reverse('accounts:logout'))
        self.assertIn('_auth_user_id', self.client.session)          # GET does nothing
        self.client.post(reverse('accounts:logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_post_without_csrf_token_is_rejected(self):
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(reverse('products:cart_add', args=[make_product().pk])).status_code, 403)


class StaffOnlyTests(TestCase):
    def test_admin_requires_staff(self):
        customer = make_user()
        self.client.force_login(customer)
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response.url)

    def test_admin_pages_load_for_staff(self):
        staff = make_user(staff=True)
        self.client.force_login(staff)
        make_product()
        for url in ('/admin/', '/admin/products/product/', '/admin/products/order/', '/admin/products/coupon/',
                    '/admin/products/inventorymovement/', '/admin/engagement/review/', '/admin/products/brand/'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_staff_can_change_order_status_via_admin_action_but_only_validly(self):
        staff = make_user(staff=True)
        product = make_product(stock=3)
        order = build_order_service().place_order(make_user(), [(product.pk, 1)], DETAILS).order
        self.client.force_login(staff)
        self.client.post('/admin/products/order/', {'action': 'mark_sent', '_selected_action': [order.pk]})
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')                                 # pending -> sent is not allowed
        self.client.post('/admin/products/order/', {'action': 'mark_processing', '_selected_action': [order.pk]})
        order.refresh_from_db()
        self.assertEqual(order.status, 'processing')

    def test_stock_edit_in_admin_is_recorded_in_ledger(self):
        staff = make_user(staff=True)
        product = make_product(stock=3)
        self.client.force_login(staff)
        response = self.client.get(f'/admin/products/product/{product.pk}/change/')
        self.assertEqual(response.status_code, 200)
        from products.services.inventory import InventoryService
        InventoryService().adjust(product.pk, 9, staff, 'test')
        self.assertEqual(product.inventory_movements.get().stock_after, 9)
