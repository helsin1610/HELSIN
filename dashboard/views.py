from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render

from . import selectors


@staff_member_required
def home(request):
    """Staff-only analytics.  Non-staff users are redirected to the admin login and see nothing."""
    start, end, label, key = selectors.resolve_period(request.GET)
    daily = selectors.daily_sales(start, end)
    peak = max((d['amount'] or 0 for d in daily), default=0)
    for entry in daily:
        entry['height'] = int((entry['amount'] or 0) * 100 / peak) if peak else 0
    context = {
        'period_key': key, 'period_label': label, 'date_from': request.GET.get('from', ''), 'date_to': request.GET.get('to', ''),
        'summary': selectors.sales_summary(start, end),
        'statuses': selectors.status_breakdown(start, end),
        'payments': selectors.payment_breakdown(start, end),
        'best_sellers': selectors.best_sellers(start, end),
        'daily': daily,
        'low_stock': selectors.low_stock(settings.HELSIN_LOW_STOCK_THRESHOLD),
        'low_stock_threshold': settings.HELSIN_LOW_STOCK_THRESHOLD,
        'out_of_stock': selectors.out_of_stock(),
        'recent_orders': selectors.recent_orders(),
        'movements': selectors.recent_movements(),
        'open_counts': selectors.open_order_counts(),
    }
    return render(request, 'dashboard/home.html', context)
