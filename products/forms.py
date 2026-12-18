"""Input validation for storefront forms."""
import re
import uuid

from django import forms

from helsin.persian import normalize_persian, parse_amount, to_ascii_digits

from .selectors import AVAILABILITY_CHOICES, SORT_CHOICES

_MOBILE = re.compile(r'^(?:\+98|0098|98|0)?(9\d{9})$')
_LANDLINE = re.compile(r'^0[1-8]\d{9}$')


def normalize_phone(raw):
    """Return the phone number as ``09xxxxxxxxx`` / ``0xx xxxxxxxx`` digits, or ``None`` when invalid."""
    digits = re.sub(r'[\s\-()]', '', to_ascii_digits(raw or ''))
    mobile = _MOBILE.match(digits)
    if mobile:
        return '0' + mobile.group(1)
    if _LANDLINE.match(digits):
        return digits
    return None


class CatalogFilterForm(forms.Form):
    """GET filters.  Invalid values never raise: they are dropped and reported via ``errors``."""
    q = forms.CharField(required=False, max_length=100)
    category = forms.SlugField(required=False, allow_unicode=True, max_length=100)
    brand = forms.SlugField(required=False, allow_unicode=True, max_length=100)
    min_price = forms.CharField(required=False, max_length=20)
    max_price = forms.CharField(required=False, max_length=20)
    availability = forms.ChoiceField(required=False, choices=AVAILABILITY_CHOICES)
    sort = forms.ChoiceField(required=False, choices=SORT_CHOICES)
    page = forms.CharField(required=False, max_length=6)

    def clean_min_price(self):
        return self._amount('min_price')

    def clean_max_price(self):
        return self._amount('max_price')

    def _amount(self, name):
        raw = self.cleaned_data.get(name)
        if not raw:
            return None
        value = parse_amount(raw)
        if value is None:
            raise forms.ValidationError('مبلغ واردشده معتبر نیست.')
        return value

    def filters(self):
        """Validated filters with safe defaults for anything invalid or missing."""
        data = self.cleaned_data if self.is_valid() else {
            name: self.cleaned_data.get(name) for name in self.fields if name in getattr(self, 'cleaned_data', {})}
        min_price, max_price = data.get('min_price'), data.get('max_price')
        if min_price is not None and max_price is not None and min_price > max_price:
            min_price, max_price = max_price, min_price
        return {
            'q': (data.get('q') or '').strip(),
            'category': data.get('category') or None,
            'brand': data.get('brand') or None,
            'min_price': min_price,
            'max_price': max_price,
            'availability': data.get('availability') or 'all',
            'sort': data.get('sort') or 'newest',
        }

    def page_number(self):
        raw = to_ascii_digits((self.cleaned_data.get('page') if hasattr(self, 'cleaned_data') else '') or '1')
        return int(raw) if raw.isdigit() and 0 < int(raw) < 10000 else 1


class AddToCartForm(forms.Form):
    quantity = forms.IntegerField(min_value=1, max_value=99, initial=1, required=False)

    def clean_quantity(self):
        return self.cleaned_data.get('quantity') or 1


class CouponForm(forms.Form):
    code = forms.CharField(max_length=40, strip=True)

    def clean_code(self):
        return normalize_persian(self.cleaned_data['code']).upper().replace(' ', '')


class CheckoutForm(forms.Form):
    full_name = forms.CharField(min_length=3, max_length=150, strip=True)
    phone = forms.CharField(max_length=25)
    province = forms.CharField(max_length=60, required=False, strip=True)
    city = forms.CharField(max_length=60, required=False, strip=True)
    address = forms.CharField(min_length=10, max_length=600, strip=True)
    postal_code = forms.CharField(max_length=20, required=False)
    shipping_method = forms.ChoiceField(required=False)
    expected_total = forms.CharField(required=False, max_length=20)
    checkout_token = forms.CharField(required=False, max_length=64)

    error_messages = {
        'full_name': 'نام و نام خانوادگی را کامل وارد کنید.',
        'phone': 'شماره تماس معتبر نیست (نمونه: ۰۹۱۲۳۴۵۶۷۸۹).',
        'address': 'نشانی کامل را حداقل در ۱۰ نویسه وارد کنید.',
    }

    def __init__(self, *args, shipping_choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['shipping_method'].choices = list(shipping_choices)
        for name, message in self.error_messages.items():
            self.fields[name].error_messages.update({'required': message, 'min_length': message, 'max_length': message})
        self.fields['shipping_method'].error_messages['invalid_choice'] = 'روش ارسال معتبر نیست.'

    def clean_shipping_method(self):
        from django.conf import settings
        return self.cleaned_data.get('shipping_method') or settings.HELSIN_DEFAULT_SHIPPING_METHOD

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data['phone'])
        if phone is None:
            raise forms.ValidationError(self.error_messages['phone'])
        return phone

    def clean_postal_code(self):
        code = to_ascii_digits(self.cleaned_data.get('postal_code') or '').strip()
        if code and not re.fullmatch(r'\d{10}', code):
            raise forms.ValidationError('کد پستی باید ۱۰ رقم باشد.')
        return code

    def clean_expected_total(self):
        raw = self.cleaned_data.get('expected_total')
        if not raw:
            return None
        value = parse_amount(raw)
        if value is None:
            raise forms.ValidationError('مبلغ نامعتبر است.')
        return value

    def clean_checkout_token(self):
        token = (self.cleaned_data.get('checkout_token') or '').strip()
        if token and not re.fullmatch(r'[0-9a-f]{32}', token):
            raise forms.ValidationError('شناسه فرم نامعتبر است.')
        return token

    @staticmethod
    def new_token():
        return uuid.uuid4().hex
