"""Storefront views.  Thin controllers: validation is in forms, rules are in services, reads in selectors.

URL names of the original project (home, catalog, detail, cart, cart_add, cart_update, checkout,
my_orders, order_success) are unchanged.
"""
import logging
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from engagement import selectors as engagement
from engagement.forms import ReviewForm
from engagement.services import CompareList
from helsin import ratelimit

from . import selectors
from .forms import AddToCartForm, CatalogFilterForm, CheckoutForm, CouponForm
from .models import Category, Order, Payment, Product
from .services import ShippingDetails, build_order_service, build_payment_service, build_pricing_service
from .services.cart import SessionCart
from .services.errors import CartError, OrderError, PaymentError, StoreError

logger = logging.getLogger('helsin.store')
PAGE_SIZE = 12


# ----------------------------------------------------------------------------- browsing
def home(request):
    base = selectors.storefront_products()
    featured = engagement.with_rating_stats(base.filter(is_featured=True))[:4]
    latest = engagement.with_rating_stats(base.filter(is_new=True))[:4]
    categories = Category.objects.all()[:6]
    return render(request, 'products/home.html', {'featured': featured, 'latest': latest, 'categories': categories})


def catalog(request):
    form = CatalogFilterForm(request.GET)
    filters = form.filters()
    if form.errors:
        for errors in form.errors.values():
            for error in errors:
                messages.warning(request, f'فیلتر نامعتبر نادیده گرفته شد: {error}')
    queryset = engagement.with_rating_stats(selectors.search_products(**filters))
    page = Paginator(queryset, PAGE_SIZE).get_page(form.page_number())
    context = {
        'page': page,
        'products': page.object_list,
        'total_count': page.paginator.count,
        'categories': selectors.catalog_categories(),
        'brands': selectors.catalog_brands(),
        'query': filters['q'],
        'selected_category': filters['category'] or '',
        'selected_brand': filters['brand'] or '',
        'min_price': filters['min_price'] if filters['min_price'] is not None else '',
        'max_price': filters['max_price'] if filters['max_price'] is not None else '',
        'availability': filters['availability'],
        'sort': filters['sort'],
        'sort_choices': selectors.SORT_CHOICES,
        'availability_choices': selectors.AVAILABILITY_CHOICES,
        'favorite_ids': engagement.favorite_product_ids(request.user),
    }
    return render(request, 'products/catalog.html', context)


def detail(request, slug):
    product = selectors.get_storefront_product(slug)
    if product is None:
        raise Http404
    summary = engagement.rating_summary(product)
    reviews = engagement.approved_reviews(product)[:10]
    related = engagement.with_rating_stats(Product.objects.filter(pk__in=[p.pk for p in selectors.related_products(product)]).select_related('category', 'brand'))
    context = {
        'product': product,
        'gallery': product.gallery.all(),
        'specs': (product.specifications or {}).items(),
        'related': related,
        'summary': summary,
        'reviews': reviews,
        'review_form': ReviewForm(),
        'my_review': engagement.user_review(request.user, product),
        'is_favorite': product.pk in engagement.favorite_product_ids(request.user),
        'in_compare': product.pk in CompareList(request.session).ids(),
        'can_review': request.user.is_authenticated,
    }
    return render(request, 'products/detail.html', context)


# ----------------------------------------------------------------------------- cart
def _cart_context(request):
    cart = SessionCart(request.session)
    lines = cart.lines()
    pricing = build_pricing_service()
    code = request.session.get('coupon_code', '')
    valid_codes = {c for c, _title in pricing.shipping.choices()}
    shipping = request.GET.get('shipping')
    if shipping not in valid_codes:
        shipping = settings.HELSIN_DEFAULT_SHIPPING_METHOD
    quote = pricing.quote([(l.product, l.quantity) for l in lines], request.user, code, shipping)
    if code and quote.coupon_error:
        request.session.pop('coupon_code', None)          # drop a coupon that stopped being valid
    return cart, lines, quote, pricing


def cart_detail(request):
    cart, lines, quote, pricing = _cart_context(request)
    context = {
        'items': lines,
        'quote': quote,
        'total': quote.subtotal,
        'coupon_code': request.session.get('coupon_code', ''),
        'has_problems': any(line.problem for line in lines),
        'shipping_methods': pricing.shipping.all(),
    }
    return render(request, 'products/cart.html', context)


def cart_add(request, product_id):
    if request.method != 'POST':                       # original behaviour: GET just returns to the catalog
        return redirect('products:catalog')
    product = get_object_or_404(Product, pk=product_id, is_available=True)
    form = AddToCartForm(request.POST)
    quantity = form.cleaned_data['quantity'] if form.is_valid() else 1
    try:
        SessionCart(request.session).add(product.pk, quantity)
    except CartError as error:
        messages.error(request, f'{error} تعداد سبد خرید را کاهش بده.' if 'موجودی' in str(error) else str(error))
        return redirect('products:detail', slug=product.slug)
    messages.success(request, f'«{product.name}» به سبد خرید اضافه شد.')
    return redirect('products:cart')


def cart_update(request, product_id):
    if request.method != 'POST':
        return redirect('products:cart')
    try:
        SessionCart(request.session).set_quantity(product_id, request.POST.get('quantity', '1'))
    except CartError as error:
        messages.error(request, str(error))
    return redirect('products:cart')


@require_POST
def cart_remove(request, product_id):
    SessionCart(request.session).remove(product_id)
    messages.info(request, 'محصول از سبد خرید حذف شد.')
    return redirect('products:cart')


@require_POST
def cart_coupon(request):
    if request.POST.get('action') == 'remove':
        request.session.pop('coupon_code', None)
        messages.info(request, 'کد تخفیف حذف شد.')
        return redirect('products:cart')
    if not request.user.is_authenticated:
        messages.warning(request, 'برای استفاده از کد تخفیف ابتدا وارد شوید.')
        return redirect_to_login(reverse('products:cart'))
    limit = ratelimit.hit('coupon', ratelimit.identity_for(request), 10, 300)
    if not limit.allowed:
        messages.error(request, 'تعداد تلاش‌های شما زیاد بوده است. چند دقیقه بعد دوباره امتحان کنید.')
        return redirect('products:cart')
    form = CouponForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'کد تخفیف را وارد کنید.')
        return redirect('products:cart')
    lines = SessionCart(request.session).lines()
    quote = build_pricing_service().quote([(l.product, l.quantity) for l in lines], request.user, form.cleaned_data['code'])
    if quote.coupon_error:
        messages.error(request, quote.coupon_error)
    else:
        request.session['coupon_code'] = form.cleaned_data['code']
        messages.success(request, 'کد تخفیف اعمال شد.')
    return redirect('products:cart')


# ----------------------------------------------------------------------------- checkout & orders
@login_required
def checkout(request):
    cart = SessionCart(request.session)
    lines = cart.lines()
    if not lines:
        if request.method == 'POST':
            # A repeated submit (double click / back-button) after a successful order: show that order, do not bounce to the catalog.
            token = request.POST.get('checkout_token', '')
            existing = (Order.objects.filter(user=request.user, idempotency_key=token).first()
                        if re.fullmatch(r'[0-9a-f]{32}', token) else None)
            if existing:
                messages.info(request, 'این سفارش قبلاً ثبت شده است.')
                return redirect('products:order_success', order_id=existing.pk)
        messages.warning(request, 'سبد خرید خالی است یا محصولات آن دیگر موجود نیستند.')
        return redirect('products:catalog')
    if any(line.problem for line in lines):
        messages.error(request, 'موجودی بعضی اقلام تغییر کرده است. سبد خرید را اصلاح کنید.')
        return redirect('products:cart')

    pricing = build_pricing_service()
    choices = pricing.shipping.choices()
    valid_codes = {code for code, _title in choices}
    coupon_code = request.session.get('coupon_code', '')
    shipping_code = request.POST.get('shipping_method') or request.GET.get('shipping')
    if shipping_code not in valid_codes:
        shipping_code = settings.HELSIN_DEFAULT_SHIPPING_METHOD

    if request.method == 'POST':
        form = CheckoutForm(request.POST, shipping_choices=choices)
        if form.is_valid():
            data = form.cleaned_data
            token = data['checkout_token'] or CheckoutForm.new_token()
            try:
                result = build_order_service().place_order(
                    request.user, [(l.product.pk, l.quantity) for l in lines],
                    ShippingDetails(full_name=data['full_name'], phone=data['phone'], address=data['address'],
                                    postal_code=data['postal_code'], province=data['province'], city=data['city']),
                    shipping_code=data['shipping_method'], coupon_code=coupon_code or None,
                    idempotency_key=token, expected_total=data['expected_total'])
            except (StoreError, ) as error:
                messages.error(request, str(error))
                return redirect('products:cart' if isinstance(error, CartError) else 'products:checkout')
            if result.created:
                cart.clear()
                request.session.pop('coupon_code', None)
                logger.info('order placed id=%s user=%s total=%s', result.order.pk, request.user.pk, result.order.total_price)
            else:
                messages.info(request, 'این سفارش قبلاً ثبت شده است.')
            return redirect('products:order_success', order_id=result.order.pk)
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
    else:
        form = CheckoutForm(initial={'full_name': request.user.get_full_name(), 'shipping_method': shipping_code},
                            shipping_choices=choices)

    quote = pricing.quote([(l.product, l.quantity) for l in lines], request.user, coupon_code, shipping_code)
    options = []
    for method in pricing.shipping.all():
        fee = method.quote(quote.payable_subtotal)
        options.append({'code': method.code, 'title': method.title, 'fee': fee, 'total': quote.payable_subtotal + fee})
    context = {
        'form': form, 'items': [(l.product, l.quantity) for l in lines], 'lines': lines, 'total': quote.total,
        'quote': quote, 'shipping_options': options, 'selected_shipping': shipping_code,
        'checkout_token': CheckoutForm.new_token(), 'coupon_code': coupon_code,
    }
    return render(request, 'products/checkout.html', context)


def _own_order_or_404(request, order_id):
    return get_object_or_404(Order.objects.prefetch_related('items', 'status_history'), pk=order_id, user=request.user)


@login_required
def order_success(request, order_id):
    order = _own_order_or_404(request, order_id)
    return render(request, 'products/order_success.html', {'order': order, 'sandbox_enabled': settings.HELSIN_SANDBOX_PAYMENT})


@login_required
def my_orders(request):
    orders = (Order.objects.filter(user=request.user).prefetch_related('items').annotate(item_count=Count('items'))
              .order_by('-created_at', '-id'))
    page = Paginator(orders, 10).get_page(request.GET.get('page'))
    return render(request, 'products/my_orders.html', {'orders': page.object_list, 'page': page})


@login_required
def order_detail(request, order_id):
    order = _own_order_or_404(request, order_id)
    return render(request, 'products/order_detail.html', {
        'order': order, 'payments': order.payments.all(), 'sandbox_enabled': settings.HELSIN_SANDBOX_PAYMENT})


@login_required
@require_POST
def order_cancel(request, order_id):
    order = _own_order_or_404(request, order_id)
    try:
        build_order_service().cancel(order.pk, request.user)
    except OrderError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, 'سفارش شما لغو شد و موجودی کالاها به انبار بازگشت.')
    return redirect('products:order_detail', order_id=order.pk)


# ----------------------------------------------------------------------------- payment (sandbox)
@login_required
@require_POST
def payment_start(request, order_id):
    order = _own_order_or_404(request, order_id)
    service = build_payment_service()
    try:
        payment = service.start(order.pk, request.user)
    except PaymentError as error:
        messages.error(request, str(error))
        return redirect('products:order_detail', order_id=order.pk)
    return redirect(service.provider.gateway_url(payment))


def _own_payment_or_404(request, public_id):
    return get_object_or_404(Payment.objects.select_related('order'), public_id=public_id, order__user=request.user)


@login_required
def sandbox_gateway(request, public_id):
    payment = _own_payment_or_404(request, public_id)
    if not settings.HELSIN_SANDBOX_PAYMENT or not payment.is_sandbox:
        raise Http404
    provider = build_payment_service().provider
    return render(request, 'products/sandbox_gateway.html', {
        'payment': payment,
        'success_signature': provider.sign(payment, 'success'),
        'failure_signature': provider.sign(payment, 'failure'),
    })


@login_required
@require_POST
def sandbox_callback(request, public_id):
    payment = _own_payment_or_404(request, public_id)
    service = build_payment_service()
    try:
        payment = service.complete(payment.public_id, request.POST)
    except PaymentError as error:
        messages.error(request, str(error))
        return redirect('products:order_detail', order_id=payment.order_id)
    if payment.status == Payment.SUCCEEDED:
        messages.success(request, 'پرداخت آزمایشی با موفقیت تأیید شد. (این یک پرداخت واقعی نبود)')
    else:
        messages.error(request, 'پرداخت آزمایشی ناموفق بود. می‌توانید دوباره تلاش کنید.')
    return redirect('products:order_detail', order_id=payment.order_id)
