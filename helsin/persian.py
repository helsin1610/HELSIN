"""Persian text helpers: search normalisation and digit / money formatting.

Used by the product search index, the catalog filters, the AI agent and the template filters.
"""
import re
import unicodedata
from decimal import Decimal

_LETTER_MAP = str.maketrans({
    'ي': 'ی',   # Arabic Yeh -> Persian Yeh
    'ى': 'ی',   # Arabic Alef Maksura -> Persian Yeh
    'ك': 'ک',   # Arabic Kaf -> Persian Keheh
    'ۀ': 'ه',
    'ة': 'ه',
    'ؤ': 'و',
    'أ': 'ا',
    'إ': 'ا',
    'ٱ': 'ا',
})
_DIGIT_MAP = {ord(c): str(i) for i, c in enumerate('۰۱۲۳۴۵۶۷۸۹')}
_DIGIT_MAP.update({ord(c): str(i) for i, c in enumerate('٠١٢٣٤٥٦٧٨٩')})
_TO_PERSIAN_DIGITS = {ord(str(i)): c for i, c in enumerate('۰۱۲۳۴۵۶۷۸۹')}
_DIACRITICS = re.compile('[ً-ٰٟـ]')   # harakat + dagger alef + tatweel
_SPACE_LIKE = re.compile(r'[\s‌‍‏‎ ]+')
_THOUSANDS_SEP = '٬'


def to_ascii_digits(text):
    """Convert Persian and Arabic-Indic digits to ASCII digits."""
    return str(text).translate(_DIGIT_MAP)


def to_persian_digits(text):
    return str(text).translate(_TO_PERSIAN_DIGITS)


def normalize_persian(text):
    """Return a canonical, lower-case form of ``text`` suitable for substring matching.

    * Arabic Yeh/Kaf variants become the Persian letters,
    * Persian / Arabic-Indic digits become ASCII digits,
    * diacritics and tatweel are removed,
    * zero-width non-joiners and any run of whitespace collapse to one space.
    """
    if not text:
        return ''
    value = unicodedata.normalize('NFKC', str(text))
    value = value.translate(_LETTER_MAP).translate(_DIGIT_MAP)
    value = _DIACRITICS.sub('', value)
    value = _SPACE_LIKE.sub(' ', value)
    return value.strip().lower()


def search_tokens(text):
    return [token for token in normalize_persian(text).split(' ') if token]


def parse_amount(text):
    """Parse a user-typed amount (any digit script, optional separators) into an int, or None."""
    if text is None:
        return None
    cleaned = to_ascii_digits(str(text))
    cleaned = re.sub(r'[,٬٫‌\s٬،]', '', cleaned)
    if not cleaned.isdigit():
        return None
    return int(cleaned)


def format_money(value, persian_digits=True):
    """Format a whole-toman amount with thousands separators, e.g. ``۶۸۵٬۰۰۰``."""
    if value is None:
        return ''
    number = int(Decimal(value))
    text = f'{number:,}'.replace(',', _THOUSANDS_SEP)
    return to_persian_digits(text) if persian_digits else text
