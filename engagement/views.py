"""Favorites, product comparison and review submission."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from helsin import ratelimit
from products.models import Product
from products.selectors import storefront_products
from products.services.errors import StoreError

from .forms import ReviewForm
from .selectors import favorite_product_ids, with_rating_stats
from .services import CompareList, FavoriteService, ReviewError, ReviewService


def _safe_next(request, fallback):
    target = request.POST.get('next', '')
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return fallback


@login_required
def favorites_list(request):
    ids = list(favorite_product_ids(request.user))
    products = with_rating_stats(storefront_products().filter(pk__in=ids)).order_by('-created_at')
    return render(request, 'engagement/favorites.html', {'products': products})


@login_required
@require_POST
def favorite_toggle(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_available=True)
    added = FavoriteService().toggle(request.user, product)
    messages.success(request, f'«{product.name}» ' + ('به علاقه‌مندی‌ها اضافه شد.' if added else 'از علاقه‌مندی‌ها حذف شد.'))
    return redirect(_safe_next(request, product.get_absolute_url()))


def compare_view(request):
    ids = CompareList(request.session).ids()
    products = with_rating_stats(storefront_products().filter(pk__in=ids))
    by_id = {p.pk: p for p in products}
    ordered = [by_id[i] for i in ids if i in by_id]
    spec_keys = []
    for product in ordered:
        for key in (product.specifications or {}):
            if key not in spec_keys:
                spec_keys.append(key)
    rows = [{'key': key, 'values': [(p.specifications or {}).get(key, '—') for p in ordered]} for key in spec_keys]
    return render(request, 'engagement/compare.html', {'products': ordered, 'spec_rows': rows})


@require_POST
def compare_add(request, product_id):
    try:
        product = CompareList(request.session).add(product_id)
        messages.success(request, f'«{product.name}» به فهرست مقایسه اضافه شد.')
    except StoreError as error:
        messages.error(request, str(error))
    return redirect(_safe_next(request, 'engagement:compare'))


@require_POST
def compare_remove(request, product_id):
    CompareList(request.session).remove(product_id)
    return redirect('engagement:compare')


@require_POST
def compare_clear(request):
    CompareList(request.session).clear()
    return redirect('engagement:compare')


@login_required
@require_POST
def review_create(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_available=True)
    limit = ratelimit.hit('review', ratelimit.identity_for(request), 5, 3600)
    if not limit.allowed:
        messages.error(request, 'تعداد تلاش‌های شما زیاد بوده است. کمی بعد دوباره امتحان کنید.')
        return redirect(product.get_absolute_url())
    form = ReviewForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect(product.get_absolute_url())
    try:
        ReviewService().submit(request.user, product, **form.cleaned_data)
    except ReviewError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, 'نظر شما ثبت شد و پس از تأیید مدیر نمایش داده می‌شود.')
    return redirect(product.get_absolute_url())
