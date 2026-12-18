"""Real-browser UI workflow check + screenshots (Playwright driving the system Microsoft Edge/Chrome).

Runs against a DEMO server that uses a throw-away database (never your real data):

    1. create a demo DB and seed it (see docs/DEMO_GUIDE.md section "Demo database")
    2. HELSIN_DB_NAME=helsin_demo python manage.py runserver 127.0.0.1:8001
    3. python scripts/ui_workflow_check.py --base http://127.0.0.1:8001 --accounts demo_accounts.json --out docs/submission/screenshots

``--accounts`` is a JSON file {"demo_customer": "<password>", "demo_staff": "<password>"}; the accounts must exist in the DEMO database only.
Exit code 0 = every check passed.  Results are written to <out>/../ui_test_results.json.
"""
import argparse
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument('--base', default='http://127.0.0.1:8001')
parser.add_argument('--accounts', required=True)
parser.add_argument('--out', default='docs/submission/screenshots')
args = parser.parse_args()
BASE = args.base.rstrip('/')
OUT = Path(args.out)
OUT.mkdir(parents=True, exist_ok=True)
ACCOUNTS = json.load(open(args.accounts, encoding='utf-8'))
results = []


def check(name, condition, detail=''):
    results.append({'check': name, 'passed': bool(condition), 'detail': detail})
    print(('PASS ' if condition else 'FAIL ') + name + (f' -- {detail}' if detail and not condition else ''))


def shot(page, name, full=False):
    page.wait_for_load_state('networkidle')
    time.sleep(0.4)
    page.screenshot(path=str(OUT / f'{name}.png'), full_page=full)


def login(page, username):
    page.goto(f'{BASE}/accounts/login/')
    page.fill('input[name=username]', username)
    page.fill('input[name=password]', ACCOUNTS[username])
    page.click('button[type=submit]')
    page.wait_for_load_state('networkidle')


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge', headless=True)
    ctx = browser.new_context(viewport={'width': 1366, 'height': 860}, locale='fa-IR', device_scale_factor=1)
    page = ctx.new_page()
    console_errors = []
    page.on('console', lambda m: console_errors.append(m.text + ' @ ' + str(m.location.get('url'))) if m.type == 'error' else None)
    page.on('pageerror', lambda e: console_errors.append(str(e)))
    page.on('response', lambda r: console_errors.append(f'{r.status} {r.url}') if r.status >= 400 else None)

    # ---- public pages
    page.goto(BASE + '/')
    check('home loads with hero and RTL', page.locator('h1').first.is_visible() and page.evaluate('document.documentElement.dir') == 'rtl')
    shot(page, '01_home')
    page.evaluate('window.scrollTo(0, document.body.scrollHeight)')       # lazy images load once they scroll into view
    page.wait_for_timeout(900)
    loaded = page.evaluate('Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)')
    page.evaluate('window.scrollTo(0, 0)')
    check('all images on the home page actually load', loaded)
    shot(page, '01_home_full', full=True)

    page.goto(BASE + '/products/')
    check('catalog shows product cards', page.locator('.product-card').count() >= 8)
    page.locator('.product-card img').last.scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    check('every product image on the catalog loads (no broken images)', page.evaluate('Array.from(document.querySelectorAll(".product-card img")).every(i => i.complete && i.naturalWidth > 0)'))
    shot(page, '02_catalog', full=True)
    page.goto(BASE + '/products/?q=سرم&max_price=800000&sort=price_low')
    check('catalog filter + sort works', page.locator('.product-card').count() >= 1)
    page.goto(BASE + '/products/?q=سرم&availability=in_stock&sort=popular')
    shot(page, '03_catalog_filtered')

    page.goto(BASE + '/products/glow-serum/')
    check('detail shows specs table and price', page.locator('.spec-table').is_visible() and page.locator('.detail-price').is_visible())
    check('detail shows approved reviews', page.locator('.review-card').count() >= 1)
    shot(page, '04_product_detail', full=True)

    # ---- guest actions: cart + compare
    page.click('form[action*="/cart/add/"] button[type=submit]')
    page.wait_for_load_state('networkidle')
    check('add to cart redirects to cart', '/products/cart/' in page.url)
    page.goto(BASE + '/products/glow-serum/')
    page.click('form[action*="/compare/add/"] button')
    page.goto(BASE + '/products/daily-cream/')
    page.click('form[action*="/compare/add/"] button')
    page.goto(BASE + '/compare/')
    check('compare table lists two products', page.locator('.compare-table thead th').count() == 3)
    shot(page, '05_compare')

    # ---- customer flow
    login(page, 'demo_customer')
    check('login succeeds', page.locator('.welcome-user').count() == 1)
    page.goto(BASE + '/products/cart/')
    shot(page, '06_cart')
    page.fill('#coupon-code', 'WELCOME10')
    page.click('.coupon-row button')
    page.wait_for_load_state('networkidle')
    check('coupon applied in cart', page.locator('.discount-line').count() >= 1)
    shot(page, '07_cart_coupon')
    page.click('a.button-dark[href*="checkout"]')
    page.wait_for_load_state('networkidle')
    page.fill('input[name=full_name]', 'مشتری نمونه')
    page.fill('input[name=phone]', '09121234567')
    page.fill('input[name=city]', 'تهران')
    page.fill('textarea[name=address]', 'تهران، خیابان آزمایش، پلاک ۱۰، واحد ۲')
    page.fill('input[name=postal_code]', '1234567890')
    shot(page, '08_checkout', full=True)
    total_standard = page.locator('#summary-total').inner_text()
    page.check('input[name=shipping_method][value=express]')
    check('JS updates total when shipping changes', page.locator('#summary-total').inner_text() != total_standard)
    page.check('input[name=shipping_method][value=standard]')
    page.click('.checkout-form button[type=submit]')
    page.wait_for_load_state('networkidle')
    check('order success page shown', '/success/' in page.url and page.locator('.order-success').count() == 1)
    shot(page, '09_order_success')
    page.click('button:has-text("پرداخت آزمایشی")')
    page.wait_for_load_state('networkidle')
    check('sandbox gateway is clearly labelled', page.locator('.sandbox-warning').is_visible())
    shot(page, '10_sandbox_gateway')
    page.click('button:has-text("شبیه‌سازی پرداخت موفق")')
    page.wait_for_load_state('networkidle')
    check('payment marks order paid', 'پرداخت‌شده' in page.locator('.cart-summary').inner_text())
    shot(page, '11_order_detail', full=True)
    page.goto(BASE + '/products/orders/')
    check('order history lists orders', page.locator('.order-card').count() >= 1)
    shot(page, '12_my_orders')
    page.goto(BASE + '/favorites/')
    check('favorites page lists a product', page.locator('.product-card').count() == 1)
    shot(page, '13_favorites')

    # ---- assistant
    page.goto(BASE + '/assistant/')
    page.fill('.assistant-input', 'یک سرم زیر ۷۰۰ هزار تومان پیشنهاد بده')
    page.click('.assistant-send')
    page.wait_for_selector('.assistant-card', timeout=15000)
    check('assistant answers with real product cards', page.locator('.assistant-card').count() >= 1)
    page.fill('.assistant-input', 'سرم گلو را با کرم دیلی مقایسه کن')
    page.click('.assistant-send')
    page.locator('.assistant-bot:not(.assistant-typing)').nth(2).wait_for(timeout=15000)
    page.fill('.assistant-input', 'وضعیت سفارش من چیه؟')
    page.click('.assistant-send')
    page.locator('.assistant-bot:not(.assistant-typing)').nth(3).wait_for(timeout=15000)
    check('assistant shows own order status when logged in', 'HS-' in page.locator('.assistant-bot:not(.assistant-typing)').last.inner_text())
    check('assistant states demo mode', 'نمایشی' in page.locator('[data-mode-label]').inner_text())
    shot(page, '14_assistant_page', full=False)
    page.click('.assistant-reset')
    page.wait_for_timeout(500)
    check('reset clears conversation', page.locator('.assistant-user').count() == 0)

    # floating widget on any page
    page.goto(BASE + '/products/')
    page.click('.assistant-launcher')
    page.wait_for_selector('#assistant-panel:not([hidden])')
    page.fill('#assistant-panel .assistant-input', 'هزینه ارسال چقدر است؟')
    page.click('#assistant-panel .assistant-send')
    page.locator('#assistant-panel .assistant-bot:not(.assistant-typing)').nth(1).wait_for(timeout=15000)
    shot(page, '15_assistant_widget')
    page.keyboard.press('Escape')
    check('Escape closes the widget', page.locator('#assistant-panel').is_hidden())

    # ---- customer cannot reach staff areas
    page.goto(BASE + '/manage/dashboard/')
    check('customer is redirected away from dashboard', '/admin/login' in page.url)
    page.goto(BASE + '/admin/')
    check('customer cannot open admin index', '/admin/login' in page.url)

    # ---- staff
    ctx2 = browser.new_context(viewport={'width': 1366, 'height': 860}, locale='fa-IR')
    staff = ctx2.new_page()
    staff.goto(f'{BASE}/accounts/login/')
    staff.fill('input[name=username]', 'demo_staff')
    staff.fill('input[name=password]', ACCOUNTS['demo_staff'])
    staff.click('button[type=submit]')
    staff.wait_for_load_state('networkidle')
    staff.goto(BASE + '/manage/dashboard/')
    check('staff sees the dashboard', staff.locator('.kpi').count() == 6)
    shot(staff, '16_dashboard', full=True)
    staff.goto(BASE + '/admin/products/product/')
    check('admin product list loads', staff.locator('#result_list').count() == 1)
    shot(staff, '17_admin_products')
    staff.goto(BASE + '/admin/products/order/')
    shot(staff, '18_admin_orders')
    staff.goto(BASE + '/admin/products/coupon/')
    check('admin coupons list loads', staff.locator('#result_list').count() == 1)
    staff.goto(BASE + '/admin/engagement/review/')
    check('admin reviews list loads', staff.locator('#result_list').count() == 1)
    ctx2.close()

    # ---- mobile
    mobile = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale='fa-IR')
    m = mobile.new_page()
    m.goto(BASE + '/')
    shot(m, '19_mobile_home')
    m.click('.menu-toggle')
    check('mobile menu opens', m.locator('.main-nav.is-open').count() == 1)
    shot(m, '20_mobile_menu')
    m.goto(BASE + '/products/')
    shot(m, '21_mobile_catalog')
    m.goto(BASE + '/products/glow-serum/')
    shot(m, '22_mobile_detail')
    overflow = m.evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth')
    check('no horizontal scroll on mobile product page', not overflow)
    mobile.close()

    check('no JavaScript console errors during the run', not console_errors, ' ; '.join(console_errors[:8]))
    browser.close()

passed = sum(r['passed'] for r in results)
json.dump({'total': len(results), 'passed': passed, 'results': results}, open(OUT.parent / 'ui_test_results.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'\nUI checks: {passed}/{len(results)} passed')
sys.exit(0 if passed == len(results) else 1)
