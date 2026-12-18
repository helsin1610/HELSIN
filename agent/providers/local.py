"""Deterministic LOCAL DEMO provider.

This is NOT a language model.  It is a transparent rule-based planner + templated writer that drives the same
tool loop a real model would, which makes the agent fully usable and testable offline.  Every sentence it
produces is assembled from tool results (live catalog data) or from fixed, reviewed store-help texts;
it cannot invent product characteristics.
"""
import uuid

from agent import nlu
from agent.schemas import ProviderRequest, ProviderStep, ToolCall
from helsin.persian import format_money, to_persian_digits

from .base import LLMProvider

HELP_TEXTS = {
    'cart': 'برای خرید، روی «افزودن به سبد» کنار هر محصول بزن. در صفحهٔ سبد خرید می‌توانی تعداد را تغییر بدهی یا محصول را حذف کنی؛ تعداد بیشتر از موجودی انبار پذیرفته نمی‌شود.',
    'checkout': 'مراحل خرید: ۱) محصول را به سبد اضافه کن ۲) در سبد خرید، کد تخفیف (در صورت داشتن) را وارد کن ۳) «ادامه و ثبت سفارش» را بزن و وارد حسابت شو ۴) نام، شماره تماس و نشانی را کامل کن و روش ارسال را انتخاب کن ۵) سفارش را نهایی کن. مبلغ نهایی همیشه در سرور محاسبه می‌شود.',
    'payment': 'در این نسخهٔ آموزشی درگاه پرداخت واقعی وصل نیست. بعد از ثبت سفارش می‌توانی «پرداخت آزمایشی (Sandbox)» را امتحان کنی؛ این پرداخت واقعی نیست و مبلغی کسر نمی‌شود.',
    'coupon': 'کد تخفیف را در صفحهٔ سبد خرید وارد کن. اعتبار، حداقل مبلغ سفارش، سقف تخفیف و تعداد دفعات استفاده در سرور بررسی می‌شود.',
    'cancel': 'تا وقتی سفارش در وضعیت «در انتظار بررسی» است، از صفحهٔ «جزئیات سفارش» دکمهٔ «لغو سفارش» را می‌بینی. با لغو، موجودی کالا به انبار برمی‌گردد و کد تخفیف آزاد می‌شود. من خودم سفارشی را لغو نمی‌کنم.',
    'account': 'برای ثبت سفارش و دیدن سفارش‌هایت باید وارد حساب شوی. از «ورود / عضویت» بالای صفحه می‌توانی حساب بسازی یا وارد شوی.',
    'favorites': 'بعد از ورود، روی ♡ کنار محصول بزن تا به علاقه‌مندی‌ها اضافه شود. دکمهٔ «مقایسه» هم تا چهار محصول را کنار هم نشان می‌دهد.',
    'review': 'در صفحهٔ هر محصول می‌توانی امتیاز و نظر بنویسی. نظرها پس از تأیید مدیر فروشگاه نمایش داده می‌شوند.',
}

GREETING = ('سلام! من دستیار هلسین هستم (حالت نمایشی محلی؛ به مدل زبانی متصل نیست). '
            'می‌توانم محصولات را بر اساس نیاز و بودجه‌ات پیشنهاد بدهم، دو یا چند محصول را مقایسه کنم، قیمت و موجودی را بگویم، '
            'هزینهٔ ارسال را توضیح بدهم و بعد از ورود، وضعیت سفارش‌هایت را بگویم. مثلاً بنویس: «یک سرم زیر ۷۰۰ هزار تومان پیشنهاد بده».')

ACTION_REFUSAL = ('من فقط راهنما و جست‌وجوگر محصولات هستم و خودم خرید، پرداخت، لغو سفارش، تغییر نشانی یا تغییر موجودی انجام نمی‌دهم. '
                  'این کارها را از مسیرهای رسمی فروشگاه انجام بده (سبد خرید ← ثبت سفارش، و برای لغو: صفحهٔ جزئیات سفارش). اگر بخواهی، مراحل را توضیح می‌دهم.')


def _call(name, **arguments):
    return ToolCall(id=f'local_{uuid.uuid4().hex[:10]}', name=name, arguments=arguments)


def _price(value):
    return f'{format_money(value)} تومان'


def _product_line(index, p):
    """One line per product; ``index=None`` omits the numbering."""
    parts = [f'{to_persian_digits(index)}. {p["name"]}' if index is not None else p['name']]
    if p.get('brand'):
        parts.append(f'({p["brand"]})')
    price = _price(p['price'])
    if p.get('old_price'):
        price += f' (قبلاً {_price(p["old_price"])})'
    parts.append('— ' + price)
    parts.append('— موجود' if p.get('in_stock') else '— ناموجود')
    if p.get('rating'):
        parts.append(f'— امتیاز {to_persian_digits(p["rating"])} از ۵')
    return ' '.join(parts)


class LocalDemoProvider(LLMProvider):
    name = 'local-demo'
    is_demo = True

    # ------------------------------------------------------------------ entry point
    def next_step(self, request: ProviderRequest) -> ProviderStep:
        text = request.history[-1].content
        understanding = nlu.understand(text)
        if not request.steps:
            return self._first_step(understanding)
        return self._after_tools(understanding, request)

    # ------------------------------------------------------------------ step 0: decide what to do
    def _first_step(self, u):
        if u.intent == 'greeting':
            return ProviderStep(final_text=GREETING)
        if u.intent == 'help':
            return ProviderStep(final_text=HELP_TEXTS[u.help_topic])
        if u.intent == 'action_request':
            return ProviderStep(final_text=ACTION_REFUSAL)
        if u.intent == 'order_status':
            args = {'order_number': u.order_number} if u.order_number else {}
            return ProviderStep(tool_calls=[_call('get_order_status', **args)])
        if u.intent == 'shipping':
            args = {}
            amount = u.budget.maximum or u.budget.minimum
            if amount:
                args['order_subtotal'] = int(amount)
            return ProviderStep(tool_calls=[_call('get_shipping_information', **args)])
        if u.intent == 'compare':
            if len(u.targets) < 2:
                return ProviderStep(final_text='برای مقایسه، نام دو محصول را بنویس؛ مثلاً «سرم گلو را با کرم دیلی مقایسه کن».')
            return ProviderStep(tool_calls=[_call('search_products', query=t, limit=1, match='any') for t in u.targets[:4]])
        if u.intent in {'stock', 'details'}:
            return ProviderStep(tool_calls=[_call('search_products', query=' '.join(u.terms), limit=1, match='any')])
        return ProviderStep(tool_calls=[self._search_call(u, match='all')])

    @staticmethod
    def _search_call(u, match):
        args = {'limit': 4, 'sort': u.sort, 'match': match}
        if u.terms:
            args['query'] = ' '.join(u.terms)[:100]
        if u.budget.minimum is not None:
            args['min_price'] = int(u.budget.minimum)
        if u.budget.maximum is not None:
            args['max_price'] = int(u.budget.maximum)
        if u.in_stock_only:
            args['in_stock_only'] = True
        return _call('search_products', **args)

    # ------------------------------------------------------------------ later steps: use tool results
    def _after_tools(self, u, request):
        step = request.steps[-1]
        results = list(zip(step.calls, step.results))
        name = step.calls[0].name

        if name == 'search_products':
            return self._after_search(u, request, results)
        if name == 'compare_products':
            return self._compose_compare(results[0][1])
        if name == 'get_current_stock':
            return self._compose_stock(results[0][1])
        if name == 'get_product_details':
            return self._compose_details(results[0][1])
        if name == 'get_shipping_information':
            return self._compose_shipping(results[0][1])
        if name == 'get_order_status':
            return self._compose_orders(results[0][1])
        return ProviderStep(final_text='اطلاعات لازم در دسترس نیست.')

    def _after_search(self, u, request, results):
        if u.intent == 'compare':
            ids = []
            for _call_, result in results:
                if result.ok and result.data and result.data['products']:
                    pid = result.data['products'][0]['id']
                    if pid not in ids:
                        ids.append(pid)
            if len(ids) < 2:
                return ProviderStep(final_text='نتوانستم هر دو محصول را در کاتالوگ پیدا کنم. نام محصولات را دقیق‌تر بنویس یا از صفحهٔ فروشگاه جست‌وجو کن.')
            return ProviderStep(tool_calls=[_call('compare_products', product_ids=ids[:4])])

        result = results[0][1]
        products = (result.data or {}).get('products', []) if result.ok else []
        if u.intent in {'stock', 'details'}:
            if not products:
                return ProviderStep(final_text='محصولی با این مشخصات پیدا نکردم. نام محصول را دقیق‌تر بنویس.')
            tool = 'get_current_stock' if u.intent == 'stock' else 'get_product_details'
            return ProviderStep(tool_calls=[_call(tool, product_id=products[0]['id'])])

        # recommendation
        first_args = request.steps[-1].calls[0].arguments
        if not products and first_args.get('match') == 'all' and len(u.terms) > 1 and len(request.steps) == 1:
            return ProviderStep(tool_calls=[self._search_call(u, match='any')])
        return self._compose_recommendation(u, products, relaxed=first_args.get('match') == 'any' and len(u.terms) > 1)

    # ------------------------------------------------------------------ writers
    def _compose_recommendation(self, u, products, relaxed):
        if not products:
            hints = []
            if u.budget.maximum:
                hints.append('بودجه را کمی بیشتر کن')
            hints.append('عبارت جست‌وجو را ساده‌تر بنویس')
            hints.append('از فیلترهای صفحهٔ فروشگاه استفاده کن')
            return ProviderStep(final_text='محصولی با این شرایط در کاتالوگ پیدا نکردم. ' + '، '.join(hints) + '.')
        intro = 'نزدیک‌ترین گزینه‌ها را از کاتالوگ فروشگاه پیدا کردم:' if relaxed else 'با توجه به درخواستت، این گزینه‌ها را از کاتالوگ فروشگاه پیدا کردم:'
        lines = [intro] + [_product_line(i, p) for i, p in enumerate(products, 1)]
        budget_bits = []
        if u.budget.minimum:
            budget_bits.append(f'از {_price(u.budget.minimum)}')
        if u.budget.maximum:
            budget_bits.append(f'تا {_price(u.budget.maximum)}')
        if budget_bits:
            lines.append('بودجهٔ در نظر گرفته‌شده: ' + ' '.join(budget_bits) + '.')
        lines.append('قیمت و موجودی از اطلاعات زندهٔ فروشگاه خوانده شده است؛ برای جزئیات روی کارت محصول بزن.')
        if any(p.get('is_sample_data') for p in products):
            lines.append('توجه: محصولات و قیمت‌های این نسخه نمونهٔ آموزشی هستند.')
        return ProviderStep(final_text='\n'.join(lines), product_ids=[p['id'] for p in products])

    def _compose_compare(self, result):
        if not result.ok:
            return ProviderStep(final_text='برای مقایسه حداقل دو محصول موجود در کاتالوگ لازم است.')
        data = result.data
        products = data['products']
        lines = ['مقایسهٔ محصولات بر اساس اطلاعات ثبت‌شده در فروشگاه:']
        for p in products:
            lines.append('• ' + _product_line(None, p))
        cheapest = next((p for p in products if p['id'] == data.get('cheapest_product_id')), None)
        if cheapest and len({p['price'] for p in products}) > 1:
            lines.append(f'ارزان‌ترین گزینه: {cheapest["name"]} ({_price(cheapest["price"])}).')
        specs = data.get('specifications') or {}
        if specs:
            lines.append('مشخصات:')
            for key, per_product in specs.items():
                values = ' | '.join(f'{p["name"]}: {per_product.get(str(p["id"])) or "—"}' for p in products)
                lines.append(f'– {key}: {values}')
        else:
            lines.append('مشخصات فنی ثبت‌شده‌ای برای این محصولات وجود ندارد، بنابراین مقایسه به قیمت، برند و موجودی محدود است.')
        return ProviderStep(final_text='\n'.join(lines), product_ids=[p['id'] for p in products])

    def _compose_stock(self, result):
        if not result.ok:
            return ProviderStep(final_text='این محصول را در کاتالوگ پیدا نکردم.')
        d = result.data
        if d['in_stock']:
            low = ' (موجودی کم است)' if d.get('low_stock') else ''
            text = f'«{d["name"]}» اکنون {to_persian_digits(d["stock"])} عدد موجود است{low} و قیمت آن {_price(d["price"])} است.'
        else:
            text = f'«{d["name"]}» در حال حاضر ناموجود است.'
        return ProviderStep(final_text=text, product_ids=[d['id']])

    def _compose_details(self, result):
        if not result.ok:
            return ProviderStep(final_text='این محصول را در کاتالوگ پیدا نکردم.')
        d = result.data
        lines = [f'«{d["name"]}»' + (f' از برند {d["brand"]}' if d.get('brand') else '') + f' — دسته: {d["category"]}',
                 f'قیمت: {_price(d["price"])} · ' + ('موجود' if d['in_stock'] else 'ناموجود')]
        if d.get('description'):
            lines.append('توضیحات ثبت‌شده: ' + d['description'][:300])
        specs = d.get('specifications') or {}
        if specs:
            lines.append('مشخصات: ' + '، '.join(f'{k}: {v}' for k, v in specs.items()))
        else:
            lines.append('مشخصات فنی دقیقی برای این محصول ثبت نشده است.')
        if d.get('rating_count'):
            lines.append(f'میانگین امتیاز: {to_persian_digits(d["rating_average"])} از ۵ ({to_persian_digits(d["rating_count"])} نظر)')
        return ProviderStep(final_text='\n'.join(lines), product_ids=[d['id']])

    def _compose_shipping(self, result):
        d = result.data or {}
        lines = ['روش‌های ارسال فروشگاه:']
        for m in d.get('methods', []):
            fee = 'رایگان' if m['fee_for_subtotal'] == 0 else _price(m['fee_for_subtotal'])
            extra = f' (رایگان برای سفارش‌های بالای {_price(m["free_over"])})' if m.get('free_over') else ''
            lines.append(f'• {m["title"]}: {fee}{extra}')
        lines.append(d.get('note', ''))
        lines.append(d.get('payment_note', ''))
        return ProviderStep(final_text='\n'.join(l for l in lines if l))

    def _compose_orders(self, result):
        if not result.ok:
            if result.error == 'auth_required':
                return ProviderStep(final_text='برای دیدن وضعیت سفارش‌ها باید ابتدا وارد حساب کاربری‌ات شوی.')
            return ProviderStep(final_text='سفارشی با این مشخصات در حساب تو پیدا نشد.')
        lines = ['وضعیت سفارش‌های تو:']
        for o in result.data['orders']:
            items = '، '.join(f'{i["name"]} ×{to_persian_digits(i["quantity"])}' for i in o['items'])
            lines.append(f'• {o["order_number"]}: {o["status_label"]} · پرداخت: {o["payment_label"]} · مبلغ {_price(o["total"])} · {items}')
        return ProviderStep(final_text='\n'.join(lines))
