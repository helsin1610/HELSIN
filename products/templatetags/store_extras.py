"""Template filters for money, Persian digits and star ratings."""
from django import template
from django.utils.safestring import mark_safe

from helsin.persian import format_money, to_persian_digits

register = template.Library()


@register.filter
def money(value):
    """685000 -> ۶۸۵٬۰۰۰ (whole toman, Persian digits)."""
    if value in (None, ''):
        return ''
    return format_money(value)


@register.filter
def fa_digits(value):
    return to_persian_digits(value)


@register.filter
def stars(value):
    """Render a 0-5 rating as ★/☆ characters (decorative; the number is announced separately)."""
    try:
        rounded = max(0, min(5, int(round(float(value)))))
    except (TypeError, ValueError):
        rounded = 0
    return mark_safe('<span aria-hidden="true">' + '★' * rounded + '☆' * (5 - rounded) + '</span>')


@register.simple_tag
def querystring_without(request_get, *names):
    """Re-encode the current GET parameters without ``names`` (used by pagination links)."""
    params = request_get.copy()
    for name in names:
        params.pop(name, None)
    return params.urlencode()
