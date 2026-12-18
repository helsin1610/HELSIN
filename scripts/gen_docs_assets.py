"""Generates docs/DATABASE.md, docs/diagrams/*.svg|png|mmd from the LIVE schema and from the real class names.

Run from the project root (PostgreSQL must be running):
    python scripts/gen_docs_assets.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import db_introspect  # noqa: E402  (also configures Django)
from diagram_kit import (BLUE, GOLD, INK, LINE, MUTED, SAGE, SOFT, WHITE, WINE, Svg, crow_foot, one_bar,  # noqa: E402
                         rasterize)

DOCS = ROOT / 'docs'
OUT = DOCS / 'diagrams'
OUT.mkdir(parents=True, exist_ok=True)

ROW_H, HEAD_H = 19, 30

# --------------------------------------------------------------------------------------------- ERD
ERD_LAYOUT = {   # table -> (x, y)
    'auth_user': (30, 30), 'engagement_favorite': (30, 330), 'engagement_review': (30, 500),
    'products_coupon': (390, 30), 'products_couponredemption': (390, 400), 'products_payment': (390, 600),
    'products_orderstatushistory': (390, 900),
    'products_order': (750, 30), 'products_orderitem': (750, 560), 'products_inventorymovement': (750, 760),
    'products_product': (1110, 30), 'products_productimage': (1110, 580), 'products_product_related_products': (1110, 760),
    'products_category': (1470, 30), 'products_brand': (1470, 160),
}
COMPACT_COLUMNS = {
    'auth_user': ['id', 'username', 'email', 'is_staff'],
    'products_category': ['id', 'name', 'slug'],
    'products_brand': ['id', 'name', 'slug', 'country'],
    'products_product': ['id', 'category_id', 'brand_id', 'sku', 'name', 'price', 'old_price', 'stock', 'is_available'],
    'products_productimage': ['id', 'product_id', 'image'],
    'products_product_related_products': ['id', 'from_product_id', 'to_product_id'],
    'products_coupon': ['id', 'code', 'discount_type', 'value', 'usage_limit', 'times_used'],
    'products_couponredemption': ['id', 'coupon_id', 'user_id', 'order_id', 'amount'],
    'products_order': ['id', 'user_id', 'order_number', 'status', 'payment_status', 'subtotal', 'discount_total', 'shipping_fee', 'total_price', 'coupon_id'],
    'products_orderitem': ['id', 'order_id', 'product_id', 'product_name', 'unit_price', 'quantity'],
    'products_orderstatushistory': ['id', 'order_id', 'from_status', 'to_status'],
    'products_payment': ['id', 'order_id', 'provider', 'amount', 'status'],
    'products_inventorymovement': ['id', 'product_id', 'order_id', 'change', 'stock_after', 'reason'],
    'engagement_favorite': ['id', 'user_id', 'product_id'],
    'engagement_review': ['id', 'product_id', 'user_id', 'rating', 'status'],
}
WIDTH = 280


def box_height(n):
    return HEAD_H + n * ROW_H + 6


def draw_erd(schema, compact, path):
    boxes, shown = {}, {}
    for table, (x, y) in ERD_LAYOUT.items():
        cols = schema[table]['columns']
        if compact:
            wanted = COMPACT_COLUMNS[table]
            cols = [c for c in cols if c['name'] in wanted]
        shown[table] = cols
        boxes[table] = (x, y, WIDTH, box_height(len(cols)))
    if compact:        # tighter vertical packing for the compact variant
        compact_layout = {
            'auth_user': (30, 30), 'engagement_favorite': (30, 190), 'engagement_review': (30, 320),
            'products_coupon': (380, 30), 'products_couponredemption': (380, 230), 'products_payment': (380, 400),
            'products_orderstatushistory': (380, 560),
            'products_order': (730, 30), 'products_orderitem': (730, 340), 'products_inventorymovement': (730, 520),
            'products_product': (1080, 30), 'products_productimage': (1080, 390), 'products_product_related_products': (1080, 520),
            'products_category': (1430, 30), 'products_brand': (1430, 150),
        }
        for table, (x, y) in compact_layout.items():
            boxes[table] = (x, y, WIDTH, box_height(len(shown[table])))
    width = max(b[0] + b[2] for b in boxes.values()) + 40
    height = max(b[1] + b[3] for b in boxes.values()) + 60
    svg = Svg(width, height, 'ERD HELSIN')
    svg.text(width - 30, 22, 'HELSIN — Entity Relationship Diagram (PostgreSQL ' + ('compact' if compact else 'full') + ')', size=14, weight='700', anchor='end', fill=WINE)

    def row_y(table, column):
        x, y, w, h = boxes[table]
        names = [c['name'] for c in shown[table]]
        index = names.index(column) if column in names else 0
        return y + HEAD_H + index * ROW_H + ROW_H / 2 + 2

    # relationships first (boxes are opaque and are drawn on top)
    edges = []
    for table, info in schema.items():
        for fk in info['fks']:
            parent, column = fk['ref_table'], fk['column']
            if parent not in boxes or table not in boxes or column not in [c['name'] for c in shown[table]]:
                continue
            cx, cy, cw, ch = boxes[table]
            px, py, pw, ph = boxes[parent]
            if px + pw < cx:            # parent is left of child
                edge = (table, column, parent, cx, px + pw, -1, 1)
            elif cx + cw < px:          # parent is right of child
                edge = (table, column, parent, cx + cw, px, 1, -1)
            else:                       # same column: go around the right edge
                edge = (table, column, parent, cx + cw, px + pw, 1, 1)
            edges.append(edge)
    # spread the arrival points on each parent so that individual relationships stay traceable
    arrivals = {}
    for edge in edges:
        arrivals.setdefault((edge[2], edge[4]), []).append(edge)
    for (parent, _x), group in arrivals.items():
        group.sort(key=lambda e: row_y(e[0], e[1]))
    for edge in edges:
        table, column, parent, x1, x2, d1, d2 = edge
        info = schema[table]
        group = arrivals[(parent, x2)]
        slot = group.index(edge) - (len(group) - 1) / 2
        y1 = row_y(table, column)
        y2 = row_y(parent, 'id') + slot * 7
        unique_fk = column in info['unique_columns'] or (info['pk'] and column in info['pk'])
        audit = column.endswith(('changed_by_id', 'actor_id', 'moderated_by_id'))
        bend = abs(x2 - x1) * 0.45 if x1 != x2 and abs(x2 - x1) > 80 else 70
        svg.path(f'M{x1},{y1} C{x1 + d1 * bend},{y1} {x2 + d2 * bend},{y2} {x2},{y2}', stroke=GOLD if audit else WINE,
                 sw=1.2, opacity=0.65, dash='5 4' if audit else None)
        (one_bar if unique_fk else crow_foot)(svg, x1, y1, d1)
        one_bar(svg, x2, y2, d2)

    for table, (x, y, w, h) in boxes.items():
        info = schema[table]
        svg.rect(x, y, w, h, fill=WHITE, stroke=WINE, rx=5, sw=1.4)
        svg.rect(x, y, w, HEAD_H, fill=WINE, stroke=WINE, rx=5)
        svg.rect(x, y + HEAD_H - 6, w, 6, fill=WINE, stroke=WINE, rx=0, sw=0)
        svg.text(x + 12, y + 20, table, size=13, weight='700', fill=WHITE)
        for i, col in enumerate(shown[table]):
            ry = y + HEAD_H + i * ROW_H
            if i % 2 == 0:
                svg.rect(x + 1, ry + 2, w - 2, ROW_H, fill='#faf7f2', stroke='none', rx=0, sw=0)
            name = col['name']
            badge = ''
            if name in info['pk']:
                badge = 'PK'
            elif any(fk['column'] == name for fk in info['fks']):
                badge = 'FK'
            elif name in info['unique_columns']:
                badge = 'UQ'
            if badge:
                color = {'PK': GOLD, 'FK': BLUE, 'UQ': SAGE}[badge]
                svg.rect(x + 8, ry + 5, 22, 13, fill=color, stroke=color, rx=3, sw=0)
                svg.text(x + 19, ry + 15, badge, size=9, weight='700', fill=WHITE, anchor='middle')
            svg.text(x + 38, ry + 16, name + ('' if col['nullable'] or badge == 'PK' else ' *'), size=12, weight='600' if badge in ('PK', 'FK') else '400')
            svg.text(x + w - 10, ry + 16, col['type'], size=10.5, fill=MUTED, anchor='end')
    svg.text(30, height - 18, 'PK primary key · FK foreign key · UQ unique · * NOT NULL · crow\'s foot = many side · double bar = one side (dashed gold = audit/actor links)', size=11, fill=MUTED)
    svg.save(path)


def mermaid_erd(schema):
    lines = ['erDiagram']
    relations = []
    for table, info in schema.items():
        for fk in info['fks']:
            if fk['ref_table'] in schema:
                unique = fk['column'] in info['unique_columns']
                relations.append(f'    {fk["ref_table"]} ||--{"o|" if unique else "o{"} {table} : "{fk["column"]}"')
    lines += sorted(set(relations))
    for table, info in schema.items():
        lines.append(f'    {table} {{')
        for col in info['columns']:
            tag = 'PK' if col['name'] in info['pk'] else ('FK' if any(f['column'] == col['name'] for f in info['fks']) else ('UK' if col['name'] in info['unique_columns'] else ''))
            lines.append(f'        {col["type"].replace(" ", "_").replace("(", "_").replace(")", "").replace(",", "_")} {col["name"]} {tag}'.rstrip())
        lines.append('    }')
    return '\n'.join(lines) + '\n'


# --------------------------------------------------------------------------------------------- DATABASE.md
DESCRIPTIONS = {
    'auth_user': 'کاربران (مدل داخلی Django) — مشتری و کارمند فروشگاه',
    'products_category': 'دسته‌بندی محصولات',
    'products_brand': 'برندها (فقط برندهای راستی‌آزمایی‌شده + برند نمونهٔ هلسین)',
    'products_product': 'محصولات (قیمت به تومان، موجودی، مشخصات JSON، نمایهٔ جست‌وجوی نرمال‌شده)',
    'products_product_related_products': 'جدول واسط رابطهٔ چندبه‌چند «محصولات مرتبط»',
    'products_productimage': 'گالری تصاویر محصول',
    'products_coupon': 'کوپن‌های تخفیف',
    'products_couponredemption': 'ثبت هر بار استفاده از کوپن (برای محدودیت‌ها و بازگشت هنگام لغو)',
    'products_order': 'سفارش‌ها (مبالغ، وضعیت سفارش و وضعیت پرداخت جدا از هم)',
    'products_orderitem': 'اقلام سفارش با تصویر لحظه‌ای نام/قیمت',
    'products_orderstatushistory': 'تاریخچهٔ تغییر وضعیت سفارش',
    'products_payment': 'تراکنش‌های پرداخت (فعلاً فقط Sandbox)',
    'products_inventorymovement': 'دفتر گردش موجودی',
    'engagement_favorite': 'علاقه‌مندی‌های کاربران',
    'engagement_review': 'نظرها و امتیازها (با تأیید مدیر)',
}


def write_database_md(schema):
    out = ['# طراحی پایگاه داده HELSIN (PostgreSQL 17)', '',
           'این سند **به‌صورت خودکار از کاتالوگ زندهٔ PostgreSQL تولید شده است** (`scripts/gen_docs_assets.py`) و بنابراین با پایگاه داده‌ای که برنامه واقعاً استفاده می‌کند هم‌خوان است. '
           'قراردادهای کلی: همهٔ مبالغ به **تومان** و به‌صورت `numeric(14,0)` (عدد صحیح دقیق) ذخیره می‌شوند؛ زمان‌ها `timestamptz` هستند.', '',
           '![ERD](diagrams/erd_full.png)', '', 'نمودار فشرده: `diagrams/erd_compact.png` — متن Mermaid: `diagrams/erd.mmd`', '']
    total_c = total_i = 0
    for table, info in schema.items():
        out += [f'## `{table}`', '', DESCRIPTIONS.get(table, ''), '', '| ستون | نوع | Null | پیش‌فرض | کلید |', '|---|---|---|---|---|']
        for col in info['columns']:
            key = 'PK' if col['name'] in info['pk'] else ''
            fk = next((f for f in info['fks'] if f['column'] == col['name']), None)
            if fk:
                key = f'FK → `{fk["ref_table"]}.{fk["ref_column"]}`'
            elif col['name'] in info['unique_columns']:
                key = 'UNIQUE'
            default = (col['default'] or '').replace('|', '\\|')
            if default.startswith('nextval'):
                default = 'identity/sequence'
            out.append(f'| `{col["name"]}` | `{col["type"]}` | {"بله" if col["nullable"] else "خیر"} | {default or "—"} | {key} |')
        constraints = [c for c in info['constraints'] if c['kind'] in ('CHECK', 'UNIQUE')]
        if constraints:
            out += ['', '**قیدها (CHECK / UNIQUE):**', '']
            for c in constraints:
                out.append(f'- `{c["name"]}` — `{c["definition"].replace("|", chr(92) + "|")}`')
        if info['indexes']:
            out += ['', '**ایندکس‌ها:**', '']
            for ix in info['indexes']:
                out.append(f'- `{ix["name"]}`' + (' (UNIQUE)' if 'UNIQUE' in ix['definition'] else ''))
        total_c += len(info['constraints'])
        total_i += len(info['indexes'])
        out.append('')
    out += ['---', f'**جمع:** {len(schema)} جدول، {total_c} قید (شامل کلیدهای اصلی و خارجی)، {total_i} ایندکس.']
    (DOCS / 'DATABASE.md').write_text('\n'.join(out) + '\n', encoding='utf-8')
    return total_c, total_i


# --------------------------------------------------------------------------------------------- UML helpers
def class_box(svg, x, y, w, title, stereotype, methods, fill=WHITE, head=WINE):
    h = 34 + len(methods) * 17 + 8
    svg.rect(x, y, w, h, fill=fill, stroke=head, rx=4, sw=1.5)
    svg.rect(x, y, w, 34, fill=head, stroke=head, rx=4)
    svg.rect(x, y + 28, w, 6, fill=head, stroke=head, rx=0, sw=0)
    if stereotype:
        svg.text(x + w / 2, y + 12, f'«{stereotype}»', size=9.5, fill='#f0dcd2', anchor='middle')
    svg.text(x + w / 2, y + 27, title, size=13, weight='700', fill=WHITE, anchor='middle')
    for i, method in enumerate(methods):
        svg.text(x + 10, y + 34 + 16 + i * 17, method, size=11, fill=INK, family="Consolas, 'Courier New', monospace")
    return (x, y, w, h)


def link(svg, a, b, kind='uses', label='', side=('r', 'l'), dx=0, dy=0):
    def anchor(box, side_name, offset):
        x, y, w, h = box
        return {'l': (x, y + h / 2 + offset), 'r': (x + w, y + h / 2 + offset), 't': (x + w / 2 + offset, y), 'b': (x + w / 2 + offset, y + h)}[side_name]
    x1, y1 = anchor(a, side[0], dy)
    x2, y2 = anchor(b, side[1], dx)
    marker = 'triangle' if kind == 'implements' else 'open-arrow'
    dash = '6 4' if kind in ('implements', 'uses') else None
    svg.line(x1, y1, x2, y2, stroke=MUTED if kind != 'owns' else WINE, sw=1.5, dash=dash, marker=marker)
    if label:
        svg.text((x1 + x2) / 2, (y1 + y2) / 2 - 6, label, size=10.5, fill=MUTED, anchor='middle')


def draw_class_store(path):
    svg = Svg(1500, 900, 'Class diagram - store services')
    svg.text(1470, 24, 'HELSIN — Class diagram: store services (products/services)', size=14, weight='700', anchor='end', fill=WINE)
    view = class_box(svg, 30, 60, 230, 'products.views', 'controller', ['checkout(request)', 'order_cancel(request, id)', 'payment_start(request, id)', 'cart_coupon(request)'])
    order = class_box(svg, 340, 60, 300, 'OrderService', 'service', ['place_order(user, lines, details, ...)', 'change_status(order_id, new, actor)', 'cancel(order_id, actor, by_staff)', '_create(...)  # atomic'])
    pricing = class_box(svg, 740, 60, 280, 'PricingService', 'service', ['quote(lines, user, coupon, shipping)', '  -> PriceQuote'])
    inventory = class_box(svg, 340, 290, 300, 'InventoryService', 'service', ['lock_products(ids)  # FOR UPDATE', 'deduct(product, qty, order)', 'restore(product, qty, order)', 'adjust(product_id, new_stock)'])
    coupons = class_box(svg, 740, 230, 280, 'CouponService', 'service', ['validate(code, user, subtotal, lock)', 'redeem(coupon, user, order, amt)', 'release(order)'])
    numbers = class_box(svg, 30, 290, 230, 'OrderNumberGenerator', 'helper', ['generate() -> "HS-YYMMDD-XXXXXX"'])
    refund = class_box(svg, 30, 440, 270, 'RefundHandler', 'Protocol', ['refund_order(order, actor)'], fill='#f5efe8', head=SAGE)
    payments = class_box(svg, 340, 480, 300, 'PaymentService', 'service', ['start(order_id, user)', 'complete(public_id, payload)', 'refund_order(order, actor)'])
    provider = class_box(svg, 340, 660, 300, 'PaymentProvider', 'Protocol', ['gateway_url(payment)', 'verify(payment, payload)', 'refund(payment)'], fill='#f5efe8', head=SAGE)
    sandbox = class_box(svg, 740, 660, 280, 'SandboxPaymentProvider', 'test double', ['sign(payment, outcome)  # HMAC', 'verify(...)', 'is_sandbox = True'])
    shipping_reg = class_box(svg, 1120, 60, 330, 'ShippingRegistry', 'registry', ['register(method)', 'get(code) / all() / choices()'])
    shipping = class_box(svg, 1120, 190, 330, 'ShippingMethod', 'Protocol', ['code, title', 'quote(payable_subtotal) -> Decimal'], fill='#f5efe8', head=SAGE)
    flat = class_box(svg, 1120, 320, 330, 'FlatRateShipping', 'dataclass', ['fee, free_over', 'quote(payable_subtotal)'])
    strategy = class_box(svg, 1120, 450, 330, 'DiscountStrategy', 'Protocol', ['amount(coupon, subtotal)'], fill='#f5efe8', head=SAGE)
    percent = class_box(svg, 1120, 560, 160, 'PercentageDiscount', '', ['amount(...)'])
    fixed = class_box(svg, 1300, 560, 150, 'FixedAmountDiscount', '', ['amount(...)'])
    link(svg, view, order, 'uses', '', ('r', 'l'))
    link(svg, order, pricing, 'uses', '', ('r', 'l'))
    link(svg, order, inventory, 'uses', '', ('b', 't'))
    link(svg, order, coupons, 'uses', '', ('r', 'l'), dy=40)
    link(svg, order, numbers, 'uses', '', ('l', 't'), dy=30, dx=40)
    link(svg, order, refund, 'uses', '', ('l', 't'), dy=60, dx=60)
    link(svg, payments, refund, 'implements', '', ('l', 'r'))
    link(svg, payments, provider, 'uses', '', ('b', 't'))
    link(svg, sandbox, provider, 'implements', '', ('l', 'r'))
    link(svg, pricing, shipping_reg, 'uses', '', ('r', 'l'))
    link(svg, pricing, coupons, 'uses', '', ('b', 't'))
    link(svg, shipping_reg, shipping, 'uses', '', ('b', 't'))
    link(svg, flat, shipping, 'implements', '', ('t', 'b'))
    link(svg, coupons, strategy, 'uses', 'by discount_type', ('r', 'l'), dy=20)
    link(svg, percent, strategy, 'implements', '', ('t', 'b'), dx=-60)
    link(svg, fixed, strategy, 'implements', '', ('t', 'b'), dx=60)
    svg.text(30, 880, 'solid head: dependency (uses) · dashed hollow triangle: implements · Protocol = structural interface (Dependency Inversion / Interface Segregation)', size=11, fill=MUTED)
    svg.save(path)


def draw_class_agent(path):
    svg = Svg(1500, 820, 'Class diagram - AI agent')
    svg.text(1470, 24, 'HELSIN — Class diagram: AI agent module (agent/)', size=14, weight='700', anchor='end', fill=WINE)
    views = class_box(svg, 30, 60, 250, 'agent.views', 'controller', ['api_chat(request)', 'api_reset / api_history', 'rate limit + validation'])
    orch = class_box(svg, 360, 60, 330, 'AgentOrchestrator', 'service', ['run(message, context, history)', '  # bounded loop: max_steps, max_tool_calls', '  # fallback to local provider', '  # sanitise reply, validate cards'])
    provider = class_box(svg, 790, 60, 300, 'LLMProvider', 'ABC', ['name, is_demo', 'next_step(request) -> ProviderStep'], fill='#f5efe8', head=SAGE)
    local = class_box(svg, 790, 210, 300, 'LocalDemoProvider', 'deterministic', ['next_step(request)', 'uses agent.nlu (rules, no model)', 'writes only from tool results'])
    anth = class_box(svg, 1150, 210, 320, 'AnthropicProvider', 'adapter (disabled)', ['build_payload(request)', 'parse_response(body)', 'needs HELSIN_AGENT_API_KEY'])
    registry = class_box(svg, 360, 330, 330, 'ToolRegistry', 'gate', ['execute(call, context) -> ToolResult', '  # allow-list, schema validation', '  # authentication, containment', '  # neutralise + size-cap results'])
    tool = class_box(svg, 790, 400, 300, 'Tool', 'ABC', ['name, input_schema', 'requires_auth, read_only', 'run(arguments, context)'], fill='#f5efe8', head=SAGE)
    t1 = class_box(svg, 360, 570, 200, 'SearchProductsTool', '', ['search_products'])
    t2 = class_box(svg, 580, 570, 220, 'GetProductDetailsTool', '', ['get_product_details'])
    t3 = class_box(svg, 820, 570, 220, 'CompareProductsTool', '', ['compare_products'])
    t4 = class_box(svg, 1060, 570, 200, 'GetCurrentStockTool', '', ['get_current_stock'])
    t5 = class_box(svg, 1280, 570, 200, 'GetShippingInfoTool', '', ['get_shipping_information'])
    t6 = class_box(svg, 30, 570, 310, 'GetOrderStatusTool', 'requires_auth', ['get_order_status  # own orders only'])
    security = class_box(svg, 30, 250, 280, 'agent.security', 'module', ['sanitize_user_message()', 'looks_like_injection()', 'neutralize_untrusted()', 'wrap_untrusted()', 'sanitize_reply()', 'ungrounded_prices()'])
    conv = class_box(svg, 30, 440, 280, 'SessionConversation', 'privacy', ['bounded history in session only', 'reset()  # user control'])
    selectors = class_box(svg, 1150, 400, 320, 'products.selectors / engagement.selectors', 'read-only queries', ['search_products(...)', 'storefront_products()', 'rating_summary(...)'])
    link(svg, views, orch, 'uses', '', ('r', 'l'))
    link(svg, orch, provider, 'uses', 'depends on abstraction', ('r', 'l'))
    link(svg, local, provider, 'implements', '', ('t', 'b'), dx=-60)
    link(svg, anth, provider, 'implements', '', ('t', 'r'), dx=0, dy=0)
    link(svg, orch, registry, 'uses', '', ('b', 't'))
    link(svg, registry, tool, 'uses', '', ('r', 'l'))
    for t in (t1, t2, t3, t4, t5):
        link(svg, t, tool, 'implements', '', ('t', 'b'), dx=0)
    link(svg, t6, tool, 'implements', '', ('t', 'b'))
    link(svg, tool, selectors, 'uses', 'read-only', ('r', 'l'))
    link(svg, views, security, 'uses', '', ('b', 't'))
    link(svg, views, conv, 'uses', '', ('b', 't'), dx=-20)
    svg.save(path)


def draw_use_case(path):
    svg = Svg(1400, 920, 'Use case diagram')
    svg.text(1370, 24, 'HELSIN — Use-case diagram', size=14, weight='700', anchor='end', fill=WINE)
    svg.rect(250, 50, 900, 840, fill='#fbf9f5', stroke=WINE, rx=10, sw=1.6)
    svg.text(700, 80, 'سامانه فروشگاه اینترنتی HELSIN', size=16, weight='700', anchor='middle', fill=WINE, rtl=True)
    guest = [('مرور و جست‌وجوی محصولات', 140), ('مشاهده جزئیات و نظرها', 215), ('مدیریت سبد خرید', 290), ('مقایسهٔ محصولات', 365), ('ثبت‌نام / ورود', 440)]
    customer = [('ثبت سفارش و انتخاب ارسال', 530), ('اعمال کد تخفیف', 600), ('پرداخت آزمایشی (Sandbox)', 670), ('پیگیری و لغو سفارش', 740), ('علاقه‌مندی و ثبت نظر', 810)]
    manager = [('مدیریت محصول، برند و موجودی', 140), ('مدیریت سفارش و وضعیت', 215), ('مدیریت کوپن', 290), ('تأیید یا رد نظرها', 365), ('داشبورد گزارش‌ها', 440)]
    assistant = [('گفتگو با دستیار هوشمند', 530), ('پرسش وضعیت سفارش (با ورود)', 600)]
    pos = {}
    for label, y in guest:
        svg.ellipse(430, y, 150, 27)
        svg.text(430, y + 5, label, size=13, anchor='middle', rtl=True)
        pos[label] = (430, y)
    for label, y in customer:
        svg.ellipse(430, y, 150, 27, stroke=GOLD)
        svg.text(430, y + 5, label, size=13, anchor='middle', rtl=True)
        pos[label] = (430, y)
    for label, y in manager:
        svg.ellipse(960, y, 155, 27, stroke=BLUE)
        svg.text(960, y + 5, label, size=13, anchor='middle', rtl=True)
        pos[label] = (960, y)
    for label, y in assistant:
        svg.ellipse(960, y, 155, 27, stroke=SAGE)
        svg.text(960, y + 5, label, size=13, anchor='middle', rtl=True)
        pos[label] = (960, y)
    svg.actor(110, 160, 'مهمان', WINE)
    svg.actor(110, 560, 'مشتری عضو', GOLD)
    svg.actor(1290, 200, 'مدیر فروشگاه', BLUE)
    svg.actor(1290, 560, 'مهمان / مشتری', WINE)
    for label, y in guest:
        svg.line(130, 220, 280, y, stroke=MUTED, sw=1.1)
    for label, y in customer:
        svg.line(130, 620, 280, y, stroke=MUTED, sw=1.1)
    svg.path('M110,640 C110,640 200,500 200,300', stroke=WINE, sw=1.2, dash='6 4', marker='open-arrow')
    svg.text(205, 470, '«extends»', size=10.5, fill=MUTED, rtl=False)
    for label, y in manager:
        svg.line(1270, 280, 1110, y, stroke=MUTED, sw=1.1)
    for label, y in assistant:
        svg.line(1270, 640, 1110, y, stroke=MUTED, sw=1.1)
    svg.text(700, 870, 'سامانه پرداخت واقعی و سرویس پیامک در این نسخه پیاده‌سازی نشده‌اند.', size=12, fill=MUTED, anchor='middle', rtl=True)
    svg.save(path)


def draw_sequence_checkout(path):
    actors = ['مشتری (مرورگر)', 'checkout view', 'CheckoutForm', 'OrderService', 'InventoryService', 'Pricing/Coupon', 'PostgreSQL']
    xs = [110 + i * 215 for i in range(len(actors))]
    svg = Svg(1600, 1060, 'Checkout sequence diagram')
    svg.text(1570, 24, 'HELSIN — Sequence diagram: placing an order (atomic checkout)', size=14, weight='700', anchor='end', fill=WINE)
    for x, name in zip(xs, actors):
        svg.rect(x - 85, 44, 170, 38, fill=WINE, stroke=WINE, rx=5)
        svg.text(x, 68, name, size=12.5, weight='600', fill=WHITE, anchor='middle', rtl=True)
        svg.line(x, 82, x, 1030, stroke=LINE, sw=1.3, dash='4 5')
    steps = [
        (0, 1, 'POST /products/checkout/ (فرم + checkout_token)', 'sync'),
        (1, 2, 'اعتبارسنجی نام، تلفن، نشانی، کد پستی', 'sync'),
        (1, 3, 'place_order(user, lines, details, token)', 'sync'),
        (3, 6, 'BEGIN  (transaction.atomic)', 'sync'),
        (3, 4, 'lock_products(ids)', 'sync'),
        (4, 6, 'SELECT … FOR UPDATE ORDER BY id', 'sync'),
        (3, 6, 'بازبینی idempotency_key (سفارش تکراری؟)', 'sync'),
        (3, 5, 'quote(lines, user, coupon, shipping)', 'sync'),
        (5, 6, 'SELECT coupon … FOR UPDATE (در صورت وجود کد)', 'sync'),
        (3, 6, 'INSERT order  (CHECK: total = subtotal − discount + shipping)', 'sync'),
        (3, 6, 'INSERT order_items (snapshot نام/قیمت)', 'sync'),
        (3, 4, 'deduct(product, qty)  برای هر قلم', 'sync'),
        (4, 6, 'UPDATE stock + INSERT inventory_movement', 'sync'),
        (3, 5, 'redeem(coupon)  → times_used+1', 'sync'),
        (3, 6, 'INSERT status_history · COMMIT', 'sync'),
        (3, 1, 'PlacedOrder(order, created=True)', 'return'),
        (1, 0, '302 → صفحهٔ موفقیت · پاک‌شدن سبد', 'return'),
    ]
    y = 118
    for a, b, label, kind in steps:
        x1, x2 = xs[a], xs[b]
        svg.line(x1, y, x2, y, stroke=WINE if kind == 'sync' else MUTED, sw=1.6, dash=None if kind == 'sync' else '6 4', marker='arrow-wine' if kind == 'sync' else 'arrow')
        svg.text((x1 + x2) / 2, y - 7, label, size=11.5, anchor='middle', rtl=True)
        y += 44
    svg.rect(xs[1] - 70, 842, xs[6] - xs[1] + 170, 156, fill='none', stroke=GOLD, rx=8, sw=1.4, extra='stroke-dasharray="7 5"')
    svg.text(xs[1] - 56, 864, 'alt  خطا (موجودی ناکافی / کوپن نامعتبر / قیمت تغییر کرده)', size=12, weight='700', fill=GOLD, rtl=False, anchor='start')
    svg.line(xs[3], 906, xs[1], 906, stroke=MUTED, sw=1.6, dash='6 4', marker='arrow')
    svg.text((xs[3] + xs[1]) / 2, 898, 'raise InsufficientStock / CouponError / OrderError', size=11.5, anchor='middle')
    svg.line(xs[3], 946, xs[6], 946, stroke=WINE, sw=1.6, marker='arrow-wine')
    svg.text((xs[3] + xs[6]) / 2, 938, 'ROLLBACK — هیچ سفارش، کسر موجودی یا مصرف کوپنی ثبت نمی‌شود', size=11.5, anchor='middle', rtl=True)
    svg.line(xs[1], 986, xs[0], 986, stroke=MUTED, sw=1.6, dash='6 4', marker='arrow')
    svg.text((xs[1] + xs[0]) / 2, 978, 'پیام خطا · سبد حفظ می‌شود', size=11.5, anchor='middle', rtl=True)
    svg.save(path)


def layer_box(svg, x, y, w, h, title, lines, fill=WHITE, stroke=WINE):
    svg.rect(x, y, w, h, fill=fill, stroke=stroke, rx=7, sw=1.6)
    svg.text(x + w / 2, y + 24, title, size=14, weight='700', anchor='middle', fill=stroke if stroke != LINE else INK)
    for i, line in enumerate(lines):
        svg.text(x + w / 2, y + 46 + i * 18, line, size=11.5, anchor='middle', fill=INK, rtl=any('؀' <= ch <= 'ۿ' for ch in line))


def draw_architecture(path):
    svg = Svg(1500, 900, 'System architecture')
    svg.text(1470, 24, 'HELSIN — System architecture (layers and responsibilities)', size=14, weight='700', anchor='end', fill=WINE)
    layer_box(svg, 40, 60, 1420, 90, 'Browser — HTML (RTL) · CSS · JavaScript (no inline scripts, strict CSP)', ['صفحات فروشگاه · ویجت دستیار (fetch + CSRF) · پنل مدیریت Django'], fill=SOFT)
    layer_box(svg, 40, 190, 1420, 80, 'Django URL routing + security middleware', ['CSRF · Session · Auth · CSP / security headers · rate limiting (helsin/ratelimit.py)'], fill=WHITE, stroke=BLUE)
    layer_box(svg, 40, 310, 440, 150, 'Presentation (thin controllers)', ['products.views · engagement.views · accounts.views', 'dashboard.views · agent.views · api (DRF)', 'Django admin (ModelAdmin + actions)'])
    layer_box(svg, 520, 310, 440, 150, 'Validation', ['forms: CheckoutForm · CatalogFilterForm', 'CouponForm · ReviewForm · AddToCartForm', 'DRF serializers · tool-argument schema'])
    layer_box(svg, 1000, 310, 460, 150, 'AI Agent (agent/)', ['orchestrator · providers (local / adapter)', 'tool registry (6 read-only tools) · security', 'conversation (session) · product cards'], stroke=GOLD)
    layer_box(svg, 40, 500, 680, 170, 'Business logic (products/services, engagement/services)', ['SessionCart · PricingService · CouponService · ShippingRegistry', 'InventoryService · OrderService · PaymentService', 'ReviewService · FavoriteService · CompareList', 'composition root: build_order_service(), build_pricing_service() …'])
    layer_box(svg, 760, 500, 700, 170, 'Read side (selectors)', ['products.selectors: search_products · related_products', 'engagement.selectors: ratings · favorites · verified purchase', 'dashboard.selectors: sales, best sellers, stock reports', 'correlated sub-queries → no N+1 (tests/test_query_counts.py)'])
    layer_box(svg, 40, 710, 1420, 90, 'Domain models (Django ORM) — products.models · engagement.models', ['Product · Brand · Category · Order · OrderItem · Coupon · Payment · InventoryMovement · Review · Favorite …'], stroke=SAGE)
    layer_box(svg, 40, 830, 1420, 50, 'PostgreSQL 17 — constraints, indexes, row locks, transactions', [], fill='#efe7dc', stroke=WINE)
    for x in (260, 740, 1230):
        svg.line(x, 150, x, 190, stroke=MUTED, sw=1.4, marker='arrow')
        svg.line(x, 270, x, 310, stroke=MUTED, sw=1.4, marker='arrow')
    for x in (260, 740):
        svg.line(x, 460, x, 500, stroke=MUTED, sw=1.4, marker='arrow')
    svg.line(1230, 460, 1230, 500, stroke=GOLD, sw=1.4, marker='arrow')
    svg.line(380, 670, 380, 710, stroke=MUTED, sw=1.4, marker='arrow')
    svg.line(1100, 670, 1100, 710, stroke=MUTED, sw=1.4, marker='arrow')
    svg.line(740, 800, 740, 830, stroke=MUTED, sw=1.4, marker='arrow')
    svg.text(1460, 893, 'External LLM (optional, disabled by default) · Payment gateway (sandbox only)', size=11, fill=MUTED, anchor='end')
    svg.save(path)


def draw_agent_flow(path):
    svg = Svg(1500, 800, 'AI agent flow')
    svg.text(1470, 24, 'HELSIN — AI agent: request flow and security boundaries', size=14, weight='700', anchor='end', fill=WINE)
    svg.rect(30, 50, 1440, 330, fill='#fbf9f5', stroke=LINE, rx=10)
    svg.text(50, 76, 'TRUSTED (server)', size=12, weight='700', fill=WINE)
    svg.rect(30, 400, 1440, 120, fill='#f6ebe6', stroke='#d8a8a0', rx=10)
    svg.text(50, 426, 'UNTRUSTED DATA (never treated as instructions)', size=12, weight='700', fill='#a33d3d')
    layer_box(svg, 50, 100, 220, 110, '1. Customer message', ['≤ 500 chars · control chars removed', 'injection phrases flagged', 'rate limit per user / IP'], stroke=BLUE)
    layer_box(svg, 330, 100, 260, 110, '2. Orchestrator', ['bounded loop (max 4 steps, 6 tool calls)', 'asks provider for next step', 'fallback to local provider'], stroke=WINE)
    layer_box(svg, 650, 100, 250, 110, '3. Provider', ['LocalDemoProvider (default)', 'AnthropicProvider (needs key)', 'returns tool calls OR final text'], stroke=GOLD)
    layer_box(svg, 960, 100, 250, 110, '4. Tool registry', ['allow-list · schema validation', 'authentication (get_order_status)', 'read-only · exceptions contained'], stroke=WINE)
    layer_box(svg, 1260, 100, 190, 110, '5. Tools → DB', ['selectors / ORM only', 'ownership in the query', 'no SQL, no writes'], stroke=SAGE)
    for x1, x2 in ((270, 330), (590, 650), (900, 960), (1210, 1260)):
        svg.line(x1, 155, x2, 155, stroke=MUTED, sw=1.6, marker='arrow')
    svg.path('M1355,210 C1355,300 900,300 780,215', stroke=MUTED, sw=1.4, dash='5 4', marker='arrow')
    svg.text(1070, 290, 'tool results (neutralised + wrapped in <untrusted_data>)', size=11.5, fill=MUTED, anchor='middle')
    layer_box(svg, 330, 245, 300, 110, '6. Output validation', ['HTML stripped · URLs removed', 'price numbers checked vs tool data', 'cards only for ids returned by tools'], stroke=WINE)
    layer_box(svg, 700, 245, 250, 110, '7. Cards from DB', ['price · stock · image · link', 'rebuilt from the database,', 'never from model text'], stroke=SAGE)
    svg.line(630, 300, 700, 300, stroke=MUTED, sw=1.6, marker='arrow')
    layer_box(svg, 50, 245, 220, 110, 'Conversation memory', ['session only · last 8 turns', 'reset button · cleared on logout', 'no tool results stored'], stroke=BLUE)
    items = ['Product descriptions / specifications', 'Customer reviews', 'Anything inside tool results']
    for i, label in enumerate(items):
        svg.rect(60 + i * 330, 450, 300, 44, fill=WHITE, stroke='#d8a8a0', rx=6)
        svg.text(210 + i * 330, 478, label, size=12.5, anchor='middle')
    svg.text(750, 560, 'Attack → control', size=14, weight='700', anchor='middle', fill=WINE)
    rows = [('Prompt injection (user or catalog text)', 'flagged + neutralised + wrapped; model has no write tools and no extra permissions'),
            ('Cross-user data (order status)', 'identity from server session; query filters user=ctx.user; identical error for foreign/non-existent'),
            ('Unauthorized tool / SQL / OS', 'registry allow-list of 6 read-only tools; unknown names refused'),
            ('Runaway loops / cost', 'max steps, max tool calls, output tokens, message length, rate limit'),
            ('Provider outage', 'timeout → local deterministic fallback; store keeps working')]
    for i, (a, b) in enumerate(rows):
        yy = 585 + i * 34
        svg.text(1460, yy, a, size=12, weight='700', anchor='start', rtl=True)
        svg.text(1460, yy + 15, b, size=11, anchor='end', fill=INK)
    svg.save(path)


def main():
    schema = db_introspect.schema()
    full, compact = OUT / 'erd_full.svg', OUT / 'erd_compact.svg'
    draw_erd(schema, False, full)
    draw_erd(schema, True, compact)
    (OUT / 'erd.mmd').write_text(mermaid_erd(schema), encoding='utf-8')
    (DOCS / 'ER_DIAGRAM.mmd').write_text(mermaid_erd(schema), encoding='utf-8')
    constraints, indexes = write_database_md(schema)
    paths = {'class_store': draw_class_store, 'class_agent': draw_class_agent, 'use_case': draw_use_case,
             'sequence_checkout': draw_sequence_checkout, 'architecture': draw_architecture, 'agent_flow': draw_agent_flow}
    svgs = [full, compact]
    for name, fn in paths.items():
        target = OUT / f'{name}.svg'
        fn(target)
        svgs.append(target)
    rasterize(svgs, scale=2)
    print(f'tables={len(schema)} constraints={constraints} indexes={indexes}')
    for svg in svgs:
        print('wrote', svg.name, svg.with_suffix('.png').stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    main()
