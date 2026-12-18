"""Template context shared by every page (cart badge, currency label, favorites, assistant availability)."""
from django.conf import settings
from django.utils.functional import SimpleLazyObject


def _favorite_ids(user):
    from engagement.selectors import favorite_product_ids      # imported lazily: engagement depends on products
    return favorite_product_ids(user)


def store(request):
    session = getattr(request, 'session', {})
    cart = session.get('cart', {})
    compare = session.get('compare', [])
    user = getattr(request, 'user', None)
    return {
        'currency_label': settings.HELSIN_CURRENCY_LABEL,
        'cart_count': sum(int(q) for q in cart.values() if str(q).isdigit()) if isinstance(cart, dict) else 0,
        'compare_count': len(compare) if isinstance(compare, list) else 0,
        'favorite_ids': SimpleLazyObject(lambda: _favorite_ids(user)),     # evaluated only if a template uses it
        'assistant_enabled': True,
    }
