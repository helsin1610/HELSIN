"""Small rule-based Persian understanding layer used ONLY by the local demo provider.

It turns a customer sentence into an intent plus a few extracted facts (budget, order number, product words).
Everything here is pure, deterministic and unit-tested; it never touches the database.
"""
import re
from dataclasses import dataclass, field

from helsin.persian import normalize_persian, to_ascii_digits

_WORD_VALUES = {
    'یک': 1, 'دو': 2, 'سه': 3, 'چهار': 4, 'پنج': 5, 'شش': 6, 'هفت': 7, 'هشت': 8, 'نه': 9, 'ده': 10,
    'یازده': 11, 'دوازده': 12, 'سیزده': 13, 'چهارده': 14, 'پانزده': 15, 'شانزده': 16, 'هفده': 17, 'هجده': 18,
    'نوزده': 19, 'بیست': 20, 'سی': 30, 'چهل': 40, 'پنجاه': 50, 'شصت': 60, 'هفتاد': 70, 'هشتاد': 80, 'نود': 90,
    'صد': 100, 'یکصد': 100, 'دویست': 200, 'سیصد': 300, 'چهارصد': 400, 'پانصد': 500, 'ششصد': 600, 'هفتصد': 700,
    'هشتصد': 800, 'نهصد': 900,
}
_MULTIPLIERS = {'هزار': 1_000, 'میلیون': 1_000_000, 'ملیون': 1_000_000}
_CURRENCY = {'تومان', 'تومن', 'تومانی'}
_NUMBER = re.compile(r'^\d+(?:[.,٫]\d+)?$')

# Matching happens on normalised text where a zero-width non-joiner becomes a space, so «ارزان‌تر» -> «ارزان تر».
_MAX_WORDS = {'زیر', 'کمتر', 'حداکثر', 'پایین', 'بودجه', 'تا', 'ارزان'}
_MIN_WORDS = {'بالای', 'بیشتر', 'حداقل', 'بالاتر', 'گران'}

ORDER_NUMBER = re.compile(r'HS-\d{6}-[A-Z0-9]{6}')


@dataclass
class Budget:
    minimum: int | None = None
    maximum: int | None = None

    def __bool__(self):
        return self.minimum is not None or self.maximum is not None


@dataclass
class Understanding:
    intent: str
    budget: Budget = field(default_factory=Budget)
    order_number: str | None = None
    terms: list = field(default_factory=list)
    sort: str = 'newest'
    in_stock_only: bool = False
    targets: list = field(default_factory=list)       # product phrases for comparison
    help_topic: str = ''


def tokenize(text):
    return re.findall(r'\d+(?:[.,٫]\d+)?|[^\W\d_]+(?:[‌‍][^\W\d_]+)*', normalize_persian(text))


def _number_value(token):
    return float(token.replace(',', '').replace('٫', '.'))


def find_amounts(tokens):
    """Return ``[(start_index, end_index, toman_value)]`` for amounts such as «۵۰۰ هزار تومان» or «دو میلیون و پانصد هزار»."""
    amounts, i = [], 0
    while i < len(tokens):
        token = tokens[i]
        if not (_NUMBER.match(token) or token in _WORD_VALUES or token in _MULTIPLIERS):
            i += 1
            continue
        j, total, current, used_multiplier, has_number = i, 0.0, 0.0, False, False
        while j < len(tokens):
            tok = tokens[j]
            if _NUMBER.match(tok):
                current += _number_value(tok)
                has_number = True
            elif tok in _WORD_VALUES:
                current += _WORD_VALUES[tok]
                has_number = True
            elif tok in _MULTIPLIERS:
                total += (current or 1) * _MULTIPLIERS[tok]
                current, used_multiplier, has_number = 0.0, True, True
            elif tok == 'و' and j + 1 < len(tokens) and (_NUMBER.match(tokens[j + 1]) or tokens[j + 1] in _WORD_VALUES or tokens[j + 1] in _MULTIPLIERS):
                pass
            elif tok in _CURRENCY:
                j += 1
                break
            else:
                break
            j += 1
        value = int(total + current)
        # bare small numbers ("دو تا سرم") are quantities, not money
        if has_number and (used_multiplier or value >= 10_000):
            amounts.append((i, j, value))
        i = max(j, i + 1)
    return amounts


def _small_number(token):
    return (bool(_NUMBER.match(token)) and _number_value(token) < 1000) or token in _WORD_VALUES


def _share_range_multiplier(tokens):
    """«۳۰۰ تا ۵۰۰ هزار» means 300 هزار تا 500 هزار: copy the unit to the first bound."""
    out, i = [], 0
    while i < len(tokens):
        out.append(tokens[i])
        if (i + 3 < len(tokens) and _small_number(tokens[i]) and tokens[i + 1] in ('تا', 'و')
                and (_NUMBER.match(tokens[i + 2]) or tokens[i + 2] in _WORD_VALUES) and tokens[i + 3] in _MULTIPLIERS):
            out.append(tokens[i + 3])
        i += 1
    return out


def extract_budget(text):
    tokens = _share_range_multiplier(tokenize(text))
    amounts = find_amounts(tokens)
    if not amounts:
        return Budget()
    first_start = amounts[0][0]
    before = tokens[max(0, first_start - 3):first_start]
    # ranges: "بین X تا Y", "از X تا Y", "X تا Y"
    if len(amounts) >= 2:
        low, high = sorted((amounts[0][2], amounts[1][2]))
        between = tokens[amounts[0][1]:amounts[1][0]]
        if 'تا' in between or 'و' in between:
            return Budget(low, high)
    value = amounts[0][2]
    if any(word in _MIN_WORDS for word in before):
        return Budget(minimum=value)
    if any(word in _MAX_WORDS for word in before) or 'بودجه' in tokens:
        return Budget(maximum=value)
    return Budget(maximum=value) if 'تومان' in tokens or 'تومن' in tokens else Budget()


def extract_order_number(text):
    match = ORDER_NUMBER.search(to_ascii_digits(text).upper())
    return match.group(0) if match else None


_STOP_WORDS = set('''
من به را رو که این آن با از در برای یک یه تا هم یا و اگر ولی اما پس بعد قبل چه چی کدام کدوم چند چقدر چقدره
می میخوام میخواهم می‌خواهم دارم دارید دارین هست هستند باشه باشد بود است نیست کن کنید کنم کنین بده بدهید بده
پیشنهاد معرفی بگو بگویید نشون نشان بدید بدین لطفا لطفاً ممنون سلام ببخشید ببین میشه می‌شه میتونم می‌توانم
محصول محصولات کالا جنس چیزی چیز یه‌ چیزای خوب بهترین خوبی خوبیه مناسب مناسبی
زیر کمتر حداکثر حداقل بالای بیشتر بودجه تومان تومن هزار میلیون بین
مقایسه فرق تفاوت موجود موجودی موجوده مشخصات جزئیات توضیح قیمت قیمتش چنده
ارزان ارزانترین گران گرانترین جدید جدیدترین پرفروش پرفروشترین تر ترین خوام خواهم خواستم خواد خوای دنبال
عالی خوبی میخوای بخرم بخر خریدم لازم لازمه نیاز دارم
'''.split())


def extract_terms(text, removable=()):
    """Content words suitable for a catalog search (stop words, money and numbers removed)."""
    tokens = tokenize(text)
    skip = set()
    for start, end, _ in find_amounts(tokens):
        skip.update(range(start, end))
    drop = _STOP_WORDS | set(removable)
    terms = []
    for index, token in enumerate(tokens):
        if index in skip or token in drop or _NUMBER.match(token) or token in _WORD_VALUES or len(token) < 2:
            continue
        terms.append(token)
    return terms


_COMPARE_SPLIT = re.compile(r'\s+(?:و|با|یا|یا\s+اینکه|در برابر|دربرابر|vs)\s+', re.IGNORECASE)


def comparison_targets(text):
    cleaned = normalize_persian(text)
    for word in ('مقایسه کن', 'مقایسه', 'فرق', 'تفاوت', 'بین', 'کدام بهتر است', 'کدوم بهتره', 'کدام بهتره', 'چیه', 'چیست', 'را', 'رو', 'چه', 'هست', 'است'):
        cleaned = cleaned.replace(word, ' ')
    cleaned = ' '.join(cleaned.split())
    parts = [p.strip() for p in _COMPARE_SPLIT.split(' ' + cleaned + ' ') if p.strip()]
    return [' '.join(extract_terms(p)) or p for p in parts][:4]


_HELP_TOPICS = [
    ('cart', ('سبد', 'اضافه کنم', 'اضافه کردن', 'افزودن')),
    ('checkout', ('ثبت سفارش', 'تسویه', 'نهایی', 'چطور بخرم', 'چگونه بخرم', 'خرید کنم', 'چطور خرید', 'چگونه خرید')),
    ('payment', ('پرداخت', 'درگاه', 'کارت بانکی')),
    ('coupon', ('کوپن', 'کد تخفیف', 'تخفیف')),
    ('cancel', ('لغو', 'کنسل', 'انصراف')),
    ('account', ('ثبت نام', 'ثبت‌نام', 'عضویت', 'ورود', 'حساب کاربری', 'رمز')),
    ('favorites', ('علاقه', 'مقایسه لیست', 'لیست مقایسه')),
    ('review', ('نظر', 'امتیاز', 'دیدگاه')),
]


def detect_help_topic(normalized):
    for topic, keys in _HELP_TOPICS:
        if any(normalize_persian(k) in normalized for k in keys):
            return topic
    return ''


def understand(text):
    """Classify the message.  Order matters: more specific intents first."""
    normalized = normalize_persian(text)
    order_number = extract_order_number(text)
    budget = extract_budget(text)
    sort = 'newest'
    if any(w in normalized for w in ('ارزان', 'کم‌هزینه', 'اقتصادی', 'کم هزینه')):
        sort = 'price_low'
    elif any(w in normalized for w in ('گران‌ترین', 'گرانترین', 'لوکس')):
        sort = 'price_high'
    elif any(w in normalized for w in ('پرفروش', 'محبوب', 'پرطرفدار')):
        sort = 'popular'
    in_stock = 'موجود' in normalized and 'ناموجود' not in normalized

    # actions the agent must not perform itself
    if any(w in normalized for w in ('بخر برام', 'برام بخر', 'سفارش بده', 'ثبت کن', 'پرداخت کن', 'لغو کن', 'کنسل کن', 'آدرس را تغییر', 'آدرسم را عوض', 'موجودی را تغییر', 'قیمت را تغییر', 'پاک کن')):
        return Understanding('action_request', budget, order_number)
    if order_number or ('سفارش' in normalized and any(w in normalized for w in ('وضعیت', 'پیگیری', 'کجاست', 'کجا', 'رسید', 'ارسال شد'))):
        return Understanding('order_status', budget, order_number)
    if any(w in normalized for w in ('هزینه ارسال', 'هزینه پست', 'ارسال رایگان', 'روش ارسال', 'مرسوله', 'پست پیشتاز', 'تحویل', 'ارسال به', 'چند روزه', 'زمان ارسال')) or normalized.strip() in ('ارسال', 'پست'):
        return Understanding('shipping', budget, None, extract_terms(text), sort)
    if any(w in normalized for w in ('مقایسه', 'فرق', 'تفاوت')) and 'سبد' not in normalized and 'لیست' not in normalized:
        return Understanding('compare', budget, None, extract_terms(text), sort, in_stock, comparison_targets(text))
    if any(w in normalized for w in ('چطور', 'چگونه', 'راهنما', 'نحوه', 'چه جوری', 'چجوری', 'آموزش')) and detect_help_topic(normalized):
        return Understanding('help', help_topic=detect_help_topic(normalized))
    if normalized.strip() in ('راهنما', 'کمک', 'help', 'سلام', 'درود', 'hi', 'hello', 'سلام وقت بخیر', 'چه کارایی بلدی', 'چه کارهایی انجام میدی'):
        return Understanding('greeting')
    if any(w in normalized for w in ('مشخصات', 'جزئیات', 'توضیح', 'ترکیبات', 'درباره', 'اطلاعات')):
        return Understanding('details', budget, None, extract_terms(text), sort, in_stock)
    if any(w in normalized for w in ('موجود', 'موجودی', 'تموم شده', 'تمام شده', 'مونده', 'مانده')) and not budget:
        terms = extract_terms(text)
        if terms:
            return Understanding('stock', budget, None, terms, sort, in_stock)
    return Understanding('recommend', budget, None, extract_terms(text), sort, in_stock)
