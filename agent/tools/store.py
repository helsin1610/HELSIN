"""Store-information tools: shipping policy and the caller's OWN order status."""
from django.conf import settings

from agent.schemas import ToolResult
from products.models import Order
from products.services.shipping import default_registry

from .base import Tool


class GetShippingInformationTool(Tool):
    name = 'get_shipping_information'
    description = ('Describe available shipping methods and their fees. If `order_subtotal` (toman) is given, '
                   'fees are computed for that amount (free-shipping thresholds applied).')
    input_schema = {
        'type': 'object', 'additionalProperties': False,
        'properties': {'order_subtotal': {'type': 'integer', 'minimum': 0, 'maximum': 1_000_000_000}},
    }

    def run(self, arguments, context):
        from decimal import Decimal
        subtotal = Decimal(arguments.get('order_subtotal', 0))
        methods = []
        for method in default_registry().all():
            methods.append({
                'code': method.code, 'title': method.title,
                'fee_for_subtotal': int(method.quote(subtotal)) if subtotal > 0 else int(method.fee),
                'standard_fee': int(method.fee),
                'free_over': int(method.free_over) if method.free_over is not None else None,
            })
        data = {
            'methods': methods, 'currency': 'toman',
            'note': 'مقادیر هزینهٔ ارسال نمونهٔ آموزشی هستند و تعرفهٔ واقعی شرکت‌های حمل نیستند.',
            'payment_note': 'پرداخت آنلاین واقعی پیکربندی نشده است؛ فقط پرداخت آزمایشی (Sandbox) در دسترس است.'
            if settings.HELSIN_SANDBOX_PAYMENT else 'پرداخت آنلاین در دسترس نیست.',
        }
        return ToolResult(ok=True, data=data)


class GetOrderStatusTool(Tool):
    name = 'get_order_status'
    description = ('Get the status of the signed-in customer\'s OWN orders. Optionally filter by order_number '
                   '(format HS-YYMMDD-XXXXXX). Without it, the 3 most recent orders are returned.')
    requires_auth = True
    input_schema = {
        'type': 'object', 'additionalProperties': False,
        'properties': {'order_number': {'type': 'string', 'maxLength': 24, 'pattern': r'HS-\d{6}-[A-Z0-9]{6}'}},
    }

    def run(self, arguments, context):
        # Ownership is enforced in the query itself: identity comes from the server-side context, never from arguments.
        orders = Order.objects.filter(user=context.user).prefetch_related('items')
        if 'order_number' in arguments:
            orders = orders.filter(order_number=arguments['order_number'])
        orders = list(orders.order_by('-created_at')[:3])
        if not orders:
            return ToolResult(ok=False, error='order_not_found')
        data = {'orders': [{
            'order_number': o.order_number or f'#{o.pk}',
            'status': o.status, 'status_label': o.get_status_display(),
            'payment_status': o.payment_status, 'payment_label': o.get_payment_status_display(),
            'total': int(o.total_price), 'currency': 'toman',
            'created_at': o.created_at.date().isoformat(),
            'items': [{'name': i.product_name, 'quantity': i.quantity} for i in o.items.all()],
        } for o in orders]}
        return ToolResult(ok=True, data=data)
