"""Catalog tools: search, details, comparison, stock.  All read-only, all backed by the same selectors the storefront uses."""
from agent.schemas import ToolResult
from engagement.selectors import rating_summary, with_rating_stats
from helsin.persian import normalize_persian
from products import selectors
from products.models import Brand, Category

from .base import Tool

SORTS = ['newest', 'popular', 'price_low', 'price_high']


def product_payload(product, rating=None):
    """The only product facts the agent may state.  Everything comes from the database, nothing is inferred."""
    data = {
        'id': product.pk,
        'name': product.name,
        'brand': product.brand.name if product.brand_id else '',
        'category': product.category.name,
        'price': int(product.price),
        'old_price': int(product.old_price) if product.old_price else None,
        'currency': 'toman',
        'in_stock': product.stock > 0,
        'stock': product.stock,
        'url': product.get_absolute_url(),
        'sku': product.sku or '',
        'is_sample_data': product.is_sample_data,
    }
    avg = getattr(product, 'avg_rating', None)
    if avg is not None:
        data['rating'] = round(float(avg), 1)
        data['review_count'] = int(getattr(product, 'review_count', 0) or 0)
    return data


def _resolve_slug(model, value):
    """Accept either a slug or a (Persian) display name and return the slug, or ``None``."""
    if not value:
        return None
    exact = model.objects.filter(slug=value).values_list('slug', flat=True).first()
    if exact:
        return exact
    wanted = normalize_persian(value)
    for slug, name in model.objects.values_list('slug', 'name'):
        if wanted and wanted in normalize_persian(name):
            return slug
    return None


class SearchProductsTool(Tool):
    name = 'search_products'
    description = ('Search the HELSIN catalog by free-text words, category, brand, price range and availability. '
                   'Returns up to `limit` products with live price and stock.')
    input_schema = {
        'type': 'object', 'additionalProperties': False,
        'properties': {
            'query': {'type': 'string', 'maxLength': 100},
            'category': {'type': 'string', 'maxLength': 100},
            'brand': {'type': 'string', 'maxLength': 100},
            'min_price': {'type': 'integer', 'minimum': 0, 'maximum': 1_000_000_000},
            'max_price': {'type': 'integer', 'minimum': 0, 'maximum': 1_000_000_000},
            'in_stock_only': {'type': 'boolean'},
            'sort': {'type': 'string', 'enum': SORTS},
            'match': {'type': 'string', 'enum': ['all', 'any']},
            'limit': {'type': 'integer', 'minimum': 1, 'maximum': 6},
        },
    }

    def run(self, arguments, context):
        category = _resolve_slug(Category, arguments.get('category'))
        brand = _resolve_slug(Brand, arguments.get('brand'))
        queryset = selectors.search_products(
            q=arguments.get('query', ''), category=category, brand=brand,
            min_price=arguments.get('min_price'), max_price=arguments.get('max_price'),
            availability='in_stock' if arguments.get('in_stock_only') else 'all',
            sort=arguments.get('sort', 'newest'), match=arguments.get('match', 'all'))
        products = list(with_rating_stats(queryset)[:arguments.get('limit', 4)])
        data = {
            'count': len(products),
            'products': [product_payload(p) for p in products],
            'filters': {k: v for k, v in {
                'query': arguments.get('query'), 'category': category, 'brand': brand,
                'min_price': arguments.get('min_price'), 'max_price': arguments.get('max_price'),
                'match': arguments.get('match', 'all')}.items() if v not in (None, '')},
        }
        if arguments.get('category') and not category:
            data['ignored_category'] = arguments['category']
        if arguments.get('brand') and not brand:
            data['ignored_brand'] = arguments['brand']
        return ToolResult(ok=True, data=data, product_ids=[p.pk for p in products])


class GetProductDetailsTool(Tool):
    name = 'get_product_details'
    description = 'Get the stored details of ONE product (description, specifications, price, stock, rating summary).'
    input_schema = {
        'type': 'object', 'additionalProperties': False,
        'properties': {
            'product_id': {'type': 'integer', 'minimum': 1},
            'slug': {'type': 'string', 'maxLength': 200},
        },
    }

    def run(self, arguments, context):
        if ('product_id' in arguments) == ('slug' in arguments):
            return ToolResult(ok=False, error='provide exactly one of product_id or slug')
        queryset = selectors.storefront_products()
        queryset = queryset.filter(pk=arguments['product_id']) if 'product_id' in arguments else queryset.filter(slug=arguments['slug'])
        product = with_rating_stats(queryset).first()
        if product is None:
            return ToolResult(ok=False, error='product_not_found')
        data = product_payload(product)
        summary = rating_summary(product)
        data.update({
            'description': product.description[:600],
            'specifications': dict(list((product.specifications or {}).items())[:12]),
            'manufacturer': product.manufacturer,
            'rating_average': round(float(summary['average']), 1) if summary['count'] else None,
            'rating_count': summary['count'],
        })
        return ToolResult(ok=True, data=data, product_ids=[product.pk])


class CompareProductsTool(Tool):
    name = 'compare_products'
    description = 'Compare 2 to 4 products side by side (price, brand, availability, specifications) using catalog data.'
    input_schema = {
        'type': 'object', 'additionalProperties': False, 'required': ['product_ids'],
        'properties': {'product_ids': {'type': 'array', 'minItems': 2, 'maxItems': 4, 'items': {'type': 'integer', 'minimum': 1}}},
    }

    def run(self, arguments, context):
        ids = list(dict.fromkeys(arguments['product_ids']))
        found = list(with_rating_stats(selectors.storefront_products().filter(pk__in=ids)))
        by_id = {p.pk: p for p in found}
        ordered = [by_id[i] for i in ids if i in by_id]
        if len(ordered) < 2:
            return ToolResult(ok=False, error='need_at_least_two_available_products')
        spec_keys = []
        for p in ordered:
            for key in (p.specifications or {}):
                if key not in spec_keys:
                    spec_keys.append(key)
        data = {
            'products': [product_payload(p) for p in ordered],
            'specifications': {key: {str(p.pk): (p.specifications or {}).get(key, '') for p in ordered} for key in spec_keys[:12]},
            'cheapest_product_id': min(ordered, key=lambda p: p.price).pk,
            'not_found': [i for i in ids if i not in by_id],
        }
        return ToolResult(ok=True, data=data, product_ids=[p.pk for p in ordered])


class GetCurrentStockTool(Tool):
    name = 'get_current_stock'
    description = 'Get the live price and stock quantity of ONE product.'
    input_schema = {
        'type': 'object', 'additionalProperties': False, 'required': ['product_id'],
        'properties': {'product_id': {'type': 'integer', 'minimum': 1}},
    }

    def run(self, arguments, context):
        product = selectors.storefront_products().filter(pk=arguments['product_id']).first()
        if product is None:
            return ToolResult(ok=False, error='product_not_found')
        data = {'id': product.pk, 'name': product.name, 'price': int(product.price), 'in_stock': product.stock > 0,
                'stock': product.stock, 'low_stock': 0 < product.stock <= 5, 'url': product.get_absolute_url()}
        return ToolResult(ok=True, data=data, product_ids=[product.pk])
