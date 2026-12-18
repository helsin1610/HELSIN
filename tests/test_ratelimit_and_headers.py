from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from helsin import ratelimit


class RateLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_allows_up_to_limit_then_blocks(self):
        results = [ratelimit.hit('t', 'who', 3, 60).allowed for _ in range(5)]
        self.assertEqual(results, [True, True, True, False, False])

    def test_scopes_and_identities_are_independent(self):
        for _ in range(3):
            ratelimit.hit('a', 'x', 3, 60)
        self.assertFalse(ratelimit.hit('a', 'x', 3, 60).allowed)
        self.assertTrue(ratelimit.hit('b', 'x', 3, 60).allowed)
        self.assertTrue(ratelimit.hit('a', 'y', 3, 60).allowed)

    def test_reset(self):
        for _ in range(4):
            ratelimit.hit('r', 'z', 3, 60)
        ratelimit.reset('r', 'z')
        self.assertTrue(ratelimit.hit('r', 'z', 3, 60).allowed)


class SecurityHeaderTests(TestCase):
    def test_storefront_has_csp_and_permissions_policy(self):
        response = self.client.get(reverse('home'))
        csp = response['Content-Security-Policy']
        self.assertIn("default-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("'unsafe-inline'", csp.split('script-src')[1].split(';')[0])
        self.assertIn('camera=()', response['Permissions-Policy'])
        self.assertEqual(response['X-Frame-Options'], 'DENY')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')

    def test_admin_is_excluded_from_csp_but_keeps_frame_protection(self):
        response = self.client.get('/admin/login/')
        self.assertNotIn('Content-Security-Policy', response)
        self.assertEqual(response['X-Frame-Options'], 'DENY')

    def test_storefront_pages_contain_no_inline_script_or_handlers(self):
        html = self.client.get(reverse('home')).content.decode()
        self.assertNotIn('onclick=', html)
        self.assertNotIn('onsubmit=', html)
        self.assertNotRegex(html, r'<script(?![^>]*\bsrc=)[^>]*>')
