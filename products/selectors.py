"""Read-side queries for the storefront (kept out of the views).

Rating and sales figures use correlated subqueries rather than joins, so combining them never
multiplies rows (a classic Django aggregation trap).
"""
from decimal import Decimal

from django.db.models import Case, Exists, IntegerField, OuterRef, Q, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce

from helsin.persian import search_tokens

from .models import Brand, Category, OrderItem, Product

SORT_CHOICES = [
    ('newest', 'جدیدترین'),
    ('popular', 'پرفروش‌ترین'),
    ('price_low', 'ارزان‌ترین'),
    ('price_high', 'گران‌ترین'),
    ('name', 'نام محصول'),
]
AVAILABILITY_CHOICES = [('all', 'همه محصولات'), ('in_stock', 'فقط موجود')]


def storefront_products():
    """Products visible to customers (active), with category and brand preloaded."""
    return Product.objects.filter(is_available=True).select_related('category', 'brand')


def with_sales_count(queryset):
    sold = (OrderItem.objects.filter(product=OuterRef('pk')).exclude(order__status='cancelled')
            .values('product').annotate(total=Sum('quantity')).values('total'))
    return queryset.annotate(sold=Coalesce(Subquery(sold, output_field=IntegerField()), 0))


def search_products(*, q='', category=None, brand=None, min_price=None, max_price=None,
                    availability='all', sort='newest', queryset=None, match='all'):
    """Filter + sort the storefront catalog.  All arguments are already validated by ``CatalogFilterForm``.

    ``match='all'``: every search word must occur (catalog search).  ``match='any'``: at least one word
    (used by the AI agent as a relaxed second attempt).
    """
    products = queryset if queryset is not None else storefront_products()
    tokens = search_tokens(q)
    relevance = None
    if match == 'any' and tokens:
        condition, relevance = Q(), Value(0, output_field=IntegerField())
        for token in tokens:
            condition |= Q(search_text__contains=token)
            relevance = relevance + Case(When(search_text__contains=token, then=1), default=0, output_field=IntegerField())
        products = products.filter(condition).annotate(relevance=relevance)
    else:
        for token in tokens:
            products = products.filter(search_text__contains=token)
    if category:
        products = products.filter(category__slug=category)
    if brand:
        products = products.filter(brand__slug=brand)
    if min_price is not None:
        products = products.filter(price__gte=Decimal(min_price))
    if max_price is not None:
        products = products.filter(price__lte=Decimal(max_price))
    if availability == 'in_stock':
        products = products.filter(stock__gt=0)

    if sort == 'popular':
        products = with_sales_count(products).order_by('-sold', '-created_at', '-id')
    elif sort == 'price_low':
        products = products.order_by('price', 'id')
    elif sort == 'price_high':
        products = products.order_by('-price', '-id')
    elif sort == 'name':
        products = products.order_by('name', 'id')
    else:
        products = products.order_by('-created_at', '-id')
    if relevance is not None and sort in ('newest', 'name'):
        # relaxed (any-word) search: the products matching the MOST words come first
        products = products.order_by('-relevance', *products.query.order_by)
    return products


def get_storefront_product(slug):
    return storefront_products().filter(slug=slug).first()


def related_products(product, limit=4):
    """Curated related products first, then products of the same category."""
    curated = list(product.related_products.filter(is_available=True).select_related('category', 'brand')[:limit])
    if len(curated) >= limit:
        return curated
    exclude = [product.pk] + [p.pk for p in curated]
    filler = (storefront_products().filter(category=product.category).exclude(pk__in=exclude)
              .order_by('-is_featured', '-created_at')[:limit - len(curated)])
    return curated + list(filler)


def catalog_categories():
    return Category.objects.all()


def catalog_brands():
    """Active brands that actually have visible products."""
    visible = Product.objects.filter(brand=OuterRef('pk'), is_available=True)
    return Brand.objects.filter(is_active=True).filter(Exists(visible))


def price_bounds():
    from django.db.models import Max, Min
    return storefront_products().aggregate(low=Min('price'), high=Max('price'))


def products_for_ids(ids):
    """Active products by id, preserving the requested order."""
    found = storefront_products().in_bulk(list(ids))
    return [found[i] for i in ids if i in found]
