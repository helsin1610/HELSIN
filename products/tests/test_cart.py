from django.test import TestCase
from django.urls import reverse

from products.services.cart import SessionCart
from products.services.errors import CartError, InsufficientStock
from tests.factories import make_product


class FakeSession(dict):
    modified = False


class SessionCartTests(TestCase):
    def setUp(self):
        self.session = FakeSession()
        self.cart = SessionCart(self.session)
        self.product = make_product(price=100000, stock=5)

    def test_add_accumulates_and_stores_only_ids_and_quantities(self):
        self.cart.add(self.product.pk, 2)
        self.cart.add(self.product.pk, 1)
        self.assertEqual(self.session['cart'], {str(self.product.pk): 3})      # no prices / names in the session

    def test_cannot_exceed_stock(self):
        self.cart.add(self.product.pk, 5)
        with self.assertRaises(InsufficientStock):
            self.cart.add(self.product.pk, 1)

    def test_out_of_stock_and_inactive_products_cannot_be_added(self):
        sold_out = make_product(stock=0)
        hidden = make_product(is_available=False)
        with self.assertRaises(InsufficientStock):
            self.cart.add(sold_out.pk, 1)
        with self.assertRaises(CartError):
            self.cart.add(hidden.pk, 1)
        with self.assertRaises(CartError):
            self.cart.add(999999, 1)

    def test_invalid_quantities_rejected(self):
        for bad in (0, -3, 'abc', None):
            with self.subTest(bad=bad), self.assertRaises(CartError):
                self.cart.add(self.product.pk, bad)

    def test_quantity_is_clamped_to_maximum(self):
        big = make_product(stock=1000)
        self.cart.add(big.pk, 500)
        self.assertEqual(self.session['cart'][str(big.pk)], 99)

    def test_set_quantity_validates_against_stock_and_zero_removes(self):
        self.cart.add(self.product.pk, 1)
        self.cart.set_quantity(self.product.pk, 4)
        self.assertEqual(self.session['cart'][str(self.product.pk)], 4)
        with self.assertRaises(InsufficientStock):
            self.cart.set_quantity(self.product.pk, 6)
        self.cart.set_quantity(self.product.pk, 0)
        self.assertEqual(self.session['cart'], {})
        with self.assertRaises(CartError):
            self.cart.set_quantity(self.product.pk, 'x')

    def test_lines_use_database_prices_and_flag_stock_problems(self):
        self.cart.add(self.product.pk, 3)
        self.product.price = 120000
        self.product.stock = 2
        self.product.save()
        lines = self.cart.lines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].unit_price, 120000)                  # fresh price, not what was in the cart
        self.assertEqual(lines[0].line_total, 360000)
        self.assertIn('موجودی', lines[0].problem)

    def test_deactivated_products_disappear_from_lines(self):
        self.cart.add(self.product.pk, 1)
        self.product.is_available = False
        self.product.save()
        self.assertEqual(self.cart.lines(), [])

    def test_tampered_session_data_is_sanitised(self):
        self.session['cart'] = {'abc': 2, str(self.product.pk): -4, '0': 1, '7': '3', 'x': 'y'}
        self.assertEqual(self.cart._raw(), {'7': 3})
        self.session['cart'] = 'not-a-dict'
        self.assertEqual(self.cart._raw(), {})


class CartViewTests(TestCase):
    def setUp(self):
        self.product = make_product(price=100000, stock=3)

    def test_add_update_remove_flow(self):
        add_url = reverse('products:cart_add', args=[self.product.pk])
        self.assertEqual(self.client.post(add_url, {'quantity': '2'}).status_code, 302)
        self.assertEqual(self.client.session['cart'], {str(self.product.pk): 2})
        self.client.post(reverse('products:cart_update', args=[self.product.pk]), {'quantity': '3'})
        self.assertEqual(self.client.session['cart'][str(self.product.pk)], 3)
        self.client.post(reverse('products:cart_remove', args=[self.product.pk]))
        self.assertEqual(self.client.session['cart'], {})

    def test_add_over_stock_is_refused_with_message(self):
        response = self.client.post(reverse('products:cart_add', args=[self.product.pk]), {'quantity': '9'}, follow=True)
        self.assertContains(response, 'موجودی')
        self.assertNotIn(str(self.product.pk), self.client.session.get('cart', {}))

    def test_garbage_quantity_defaults_to_one(self):
        self.client.post(reverse('products:cart_add', args=[self.product.pk]), {'quantity': 'lots'})
        self.assertEqual(self.client.session['cart'][str(self.product.pk)], 1)

    def test_get_requests_do_not_mutate_the_cart(self):
        self.client.get(reverse('products:cart_add', args=[self.product.pk]))
        self.assertEqual(self.client.session.get('cart', {}), {})

    def test_cart_page_shows_totals_and_shipping(self):
        self.client.post(reverse('products:cart_add', args=[self.product.pk]), {'quantity': '2'})
        response = self.client.get(reverse('products:cart'))
        self.assertContains(response, '۲۰۰٬۰۰۰')           # subtotal
        self.assertContains(response, '۶۰٬۰۰۰')            # sample shipping fee
        self.assertContains(response, '۲۶۰٬۰۰۰')           # total
        self.assertEqual(response.context['quote'].total, 260000)

    def test_cart_page_with_unknown_shipping_param_does_not_crash(self):
        self.client.post(reverse('products:cart_add', args=[self.product.pk]))
        self.assertEqual(self.client.get(reverse('products:cart'), {'shipping': 'rocket'}).status_code, 200)

    def test_cart_badge_in_header(self):
        self.client.post(reverse('products:cart_add', args=[self.product.pk]), {'quantity': '2'})
        self.assertContains(self.client.get(reverse('home')), 'count-badge')
