"""Aggregations for the staff dashboard.

Definitions (also documented in the UI):
* *booked sales*  - orders that are not cancelled, summed by ``total_price``;
* *paid sales*    - the subset whose ``payment_status`` is ``paid``.
"""
from datetime import date, datetime, timedelta

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from products.models import InventoryMovement, Order, OrderItem, Product

ZERO = Value(0, output_field=DecimalField(max_digits=14, decimal_places=0))      # typed zero for Coalesce(Sum(money), 0)


def resolve_period(params, today=None):
    """Translate GET parameters into ``(start_datetime, end_datetime, label, key)`` in the current time zone."""
    today = today or timezone.localdate()
    key = params.get('period', '30d')
    start_date, end_date = today - timedelta(days=29), today
    label = '۳۰ روز گذشته'
    if key == 'today':
        start_date, label = today, 'امروز'
    elif key == '7d':
        start_date, label = today - timedelta(days=6), '۷ روز گذشته'
    elif key == 'custom':
        try:
            parsed_start = date.fromisoformat(params.get('from', ''))
            parsed_end = date.fromisoformat(params.get('to', ''))
            if parsed_start <= parsed_end and (parsed_end - parsed_start).days <= 366:
                start_date, end_date, label = parsed_start, parsed_end, f'{parsed_start} تا {parsed_end}'
            else:
                key = '30d'
        except ValueError:
            key = '30d'
    elif key != '30d':
        key = '30d'
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(start_date, datetime.min.time()), tz)
    end = timezone.make_aware(datetime.combine(end_date + timedelta(days=1), datetime.min.time()), tz)
    return start, end, label, key


def _orders(start, end):
    return Order.objects.filter(created_at__gte=start, created_at__lt=end)


def sales_summary(start, end):
    booked = _orders(start, end).exclude(status='cancelled')
    totals = booked.aggregate(
        count=Count('pk'), sales=Coalesce(Sum('total_price'), ZERO), discounts=Coalesce(Sum('discount_total'), ZERO),
        shipping=Coalesce(Sum('shipping_fee'), ZERO))
    paid = booked.filter(payment_status='paid').aggregate(count=Count('pk'), sales=Coalesce(Sum('total_price'), ZERO))
    count = totals['count']
    return {
        'order_count': count,
        'booked_sales': totals['sales'],
        'paid_sales': paid['sales'],
        'paid_count': paid['count'],
        'discounts': totals['discounts'],
        'shipping': totals['shipping'],
        'average_order': (totals['sales'] / count) if count else 0,
        'cancelled_count': _orders(start, end).filter(status='cancelled').count(),
    }


def status_breakdown(start, end):
    rows = _orders(start, end).values('status').annotate(n=Count('pk'), amount=Coalesce(Sum('total_price'), ZERO))
    labels = dict(Order.STATUS_CHOICES)
    by_status = {r['status']: r for r in rows}
    return [{'status': code, 'label': labels[code], 'count': by_status.get(code, {}).get('n', 0),
             'amount': by_status.get(code, {}).get('amount', 0)} for code, _ in Order.STATUS_CHOICES]


def payment_breakdown(start, end):
    rows = _orders(start, end).exclude(status='cancelled').values('payment_status').annotate(n=Count('pk'))
    labels = dict(Order.PAYMENT_CHOICES)
    return [{'label': labels.get(r['payment_status'], r['payment_status']), 'count': r['n']} for r in rows]


def best_sellers(start, end, limit=10):
    revenue = ExpressionWrapper(F('unit_price') * F('quantity'), output_field=DecimalField(max_digits=18, decimal_places=0))
    return list(
        OrderItem.objects.filter(order__created_at__gte=start, order__created_at__lt=end)
        .exclude(order__status='cancelled')
        .values('product_id', 'product_name')
        .annotate(units=Sum('quantity'), revenue=Sum(revenue))
        .order_by('-units', '-revenue')[:limit])


def daily_sales(start, end):
    rows = (_orders(start, end).exclude(status='cancelled').annotate(day=TruncDate('created_at'))
            .values('day').annotate(n=Count('pk'), amount=Sum('total_price')).order_by('day'))
    return [{'day': r['day'], 'count': r['n'], 'amount': r['amount']} for r in rows]


def low_stock(threshold, limit=20):
    return list(Product.objects.filter(is_available=True, stock__gt=0, stock__lte=threshold)
                .select_related('category').order_by('stock', 'name')[:limit])


def out_of_stock(limit=50):
    return list(Product.objects.filter(is_available=True, stock=0).select_related('category').order_by('name')[:limit])


def recent_orders(limit=8):
    return list(Order.objects.select_related('user').order_by('-created_at')[:limit])


def recent_movements(limit=8):
    return list(InventoryMovement.objects.select_related('product', 'actor').order_by('-created_at', '-id')[:limit])


def open_order_counts():
    rows = Order.objects.values('status').annotate(n=Count('pk'))
    counts = {r['status']: r['n'] for r in rows}
    return {'pending': counts.get('pending', 0), 'processing': counts.get('processing', 0),
            'sent': counts.get('sent', 0), 'completed': counts.get('completed', 0), 'cancelled': counts.get('cancelled', 0)}
