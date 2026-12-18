from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from dashboard import selectors
from products.services import ShippingDetails, build_order_service, build_payment_service
from tests.factories import clear_seed_catalog, make_coupon, make_product, make_user

DETAILS = ShippingDetails(full_name='مشتری', phone='09121234567', address='تهران، خیابان آزمایش ۱۰')


class DashboardAccessTests(TestCase):
    url = property(lambda self: reverse('dashboard:home'))

    def test_anonymous_and_customers_are_redirected_to_login_and_see_nothing(self):
        for client_user in (None, make_user()):
            if client_user:
                self.client.force_login(client_user)
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 302)
            self.assertIn('/admin/login/', response.url)

    def test_staff_sees_dashboard(self):
        self.client.force_login(make_user(staff=True))
        response = self.client.get(self.url)
        self.assertContains(response, 'داشبورد مدیریتی')

    def test_menu_link_only_for_staff(self):
        self.client.force_login(make_user())
        self.assertNotContains(self.client.get(reverse('home')), reverse('dashboard:home'))
        self.client.force_login(make_user(staff=True))
        self.assertContains(self.client.get(reverse('home')), reverse('dashboard:home'))


class DashboardNumbersTests(TestCase):
    def setUp(self):
        clear_seed_catalog()
        self.staff = make_user(staff=True)
        self.a = make_product(name='محصول الف', price=1000000, stock=10)
        self.b = make_product(name='محصول ب', price=200000, stock=5)
        self.c = make_product(name='محصول ج', price=100000, stock=0)
        service = build_order_service()
        self.u1, self.u2 = make_user(), make_user()
        make_coupon('D10', value=10)
        self.o1 = service.place_order(self.u1, [(self.a.pk, 2), (self.b.pk, 1)], DETAILS, coupon_code='D10').order      # 2.2M -> 220k discount, free ship
        self.o2 = service.place_order(self.u2, [(self.b.pk, 2)], DETAILS).order                                         # 400k + 60k ship
        self.o3 = service.place_order(self.u2, [(self.a.pk, 1)], DETAILS).order                                         # then cancelled
        service.cancel(self.o3.pk, self.u2)
        payments = build_payment_service()
        payment = payments.start(self.o2.pk, self.u2)
        payments.complete(payment.public_id, {'outcome': 'success', 'signature': payments.provider.sign(payment, 'success')})
        self.start, self.end, _, _ = selectors.resolve_period({'period': '30d'})

    def test_summary_excludes_cancelled_and_separates_paid(self):
        s = selectors.sales_summary(self.start, self.end)
        self.assertEqual(s['order_count'], 2)
        self.assertEqual(s['booked_sales'], self.o1.total_price + self.o2.total_price)
        self.assertEqual((s['paid_sales'], s['paid_count']), (self.o2.total_price, 1))
        self.assertEqual(s['discounts'], 220000)
        self.assertEqual(s['cancelled_count'], 1)
        self.assertEqual(s['average_order'], (self.o1.total_price + self.o2.total_price) / 2)

    def test_status_breakdown(self):
        by_status = {r['status']: r for r in selectors.status_breakdown(self.start, self.end)}
        self.assertEqual((by_status['pending']['count'], by_status['cancelled']['count'], by_status['completed']['count']), (2, 1, 0))

    def test_best_sellers_ignore_cancelled_orders(self):
        rows = selectors.best_sellers(self.start, self.end)
        self.assertEqual([(r['product_name'], r['units']) for r in rows], [('محصول ب', 3), ('محصول الف', 2)])
        self.assertEqual(rows[0]['revenue'], 600000)

    def test_stock_reports(self):
        self.assertEqual([(p.name, p.stock) for p in selectors.low_stock(5)], [('محصول ب', 2)])       # 5 - 1 - 2
        self.assertEqual([p.name for p in selectors.out_of_stock()], ['محصول ج'])

    def test_open_counts_and_daily_series(self):
        counts = selectors.open_order_counts()
        self.assertEqual((counts['pending'], counts['cancelled']), (2, 1))
        daily = selectors.daily_sales(self.start, self.end)
        self.assertEqual(len(daily), 1)
        self.assertEqual(daily[0]['count'], 2)

    def test_page_renders_the_numbers(self):
        self.client.force_login(self.staff)
        html = self.client.get(reverse('dashboard:home')).content.decode()
        for expected in ('محصول الف', 'محصول ب', '۲۲۰٬۰۰۰', 'در انتظار بررسی'):
            self.assertIn(expected, html)
        self.assertIn('محصول ج', html)                                           # out-of-stock list

    def test_periods_are_validated(self):
        today = date(2026, 11, 4)
        for params, key in (({'period': 'today'}, 'today'), ({'period': '7d'}, '7d'), ({'period': 'bogus'}, '30d'),
                            ({'period': 'custom', 'from': '2026-10-01', 'to': '2026-10-31'}, 'custom'),
                            ({'period': 'custom', 'from': '2026-10-31', 'to': '2026-10-01'}, '30d'),
                            ({'period': 'custom', 'from': 'x', 'to': 'y'}, '30d'),
                            ({'period': 'custom', 'from': '2020-01-01', 'to': '2026-01-01'}, '30d')):
            with self.subTest(params=params):
                self.assertEqual(selectors.resolve_period(params, today)[3], key)
        start, end, _, _ = selectors.resolve_period({'period': '7d'}, today)
        self.assertEqual((end - start).days, 7)

    def test_future_period_has_no_sales(self):
        self.client.force_login(self.staff)
        tomorrow = (timezone.localdate() + timedelta(days=2)).isoformat()
        response = self.client.get(reverse('dashboard:home'), {'period': 'custom', 'from': tomorrow, 'to': tomorrow})
        self.assertEqual(response.context['summary']['order_count'], 0)

    def test_garbage_parameters_do_not_crash(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('dashboard:home'), {'period': '<script>', 'from': 'a', 'to': 'b'}).status_code, 200)
