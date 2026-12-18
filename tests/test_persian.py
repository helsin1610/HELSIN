from django.test import SimpleTestCase

from helsin.persian import format_money, normalize_persian, parse_amount, search_tokens, to_ascii_digits, to_persian_digits


class NormalizePersianTests(SimpleTestCase):
    def test_arabic_yeh_and_kaf_become_persian(self):
        self.assertEqual(normalize_persian('كتاب علي'), normalize_persian('کتاب علی'))
        self.assertEqual(normalize_persian('ي'), 'ی')
        self.assertEqual(normalize_persian('ك'), 'ک')

    def test_digits_are_unified(self):
        self.assertEqual(normalize_persian('SPF ۵۰'), 'spf 50')
        self.assertEqual(normalize_persian('SPF ٥٠'), 'spf 50')
        self.assertEqual(to_ascii_digits('۱۲۳٤٥٦'), '123456')
        self.assertEqual(to_persian_digits('2026'), '۲۰۲۶')

    def test_zwnj_diacritics_tatweel_and_case(self):
        self.assertEqual(normalize_persian('بادی‌اسپلش'), 'بادی اسپلش')
        self.assertEqual(normalize_persian('سَرُم'), 'سرم')
        self.assertEqual(normalize_persian('مــیست'), 'میست')
        self.assertEqual(normalize_persian('  Serum   GLOW '), 'serum glow')

    def test_empty_values(self):
        self.assertEqual(normalize_persian(''), '')
        self.assertEqual(normalize_persian(None), '')
        self.assertEqual(search_tokens('   '), [])

    def test_search_tokens(self):
        self.assertEqual(search_tokens('سرم  درخشان'), ['سرم', 'درخشان'])


class MoneyTests(SimpleTestCase):
    def test_format_money(self):
        self.assertEqual(format_money(685000), '۶۸۵٬۰۰۰')
        self.assertEqual(format_money(0), '۰')
        self.assertEqual(format_money(None), '')
        self.assertEqual(format_money(1234567, persian_digits=False), '1٬234٬567')

    def test_parse_amount(self):
        self.assertEqual(parse_amount('۵۰۰٬۰۰۰'), 500000)
        self.assertEqual(parse_amount('500,000'), 500000)
        self.assertEqual(parse_amount(' 1000 '), 1000)
        self.assertIsNone(parse_amount('abc'))
        self.assertIsNone(parse_amount('-5'))
        self.assertIsNone(parse_amount(''))
        self.assertIsNone(parse_amount(None))
