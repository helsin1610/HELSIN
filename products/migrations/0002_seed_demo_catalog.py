from django.db import migrations, models


def seed_catalog(apps, schema_editor):
    Category = apps.get_model('products', 'Category')
    Product = apps.get_model('products', 'Product')
    categories = {}
    for name, slug in [
        ('مراقبت پوست', 'skincare'), ('آرایش', 'makeup'),
        ('مراقبت بدن', 'bodycare'), ('عطر و بادی‌اسپلش', 'fragrance'),
    ]:
        categories[slug], _ = Category.objects.get_or_create(slug=slug, defaults={'name': name})
    demo = [
        ('سرم درخشان‌کننده گلو', 'glow-serum', 'skincare', 'سرمی سبک برای تکمیل روتین مراقبت پوست. پیش از مصرف، ترکیبات و راهنمای درج‌شده روی بسته‌بندی را بررسی کنید.', 685000, 790000, 'serum.svg', True, True),
        ('کرم روز دیلی', 'daily-cream', 'skincare', 'کرم روز با بافت لطیف برای استفاده در روتین روزانه.', 520000, None, 'cream.svg', True, False),
        ('شوینده ملایم سافت', 'soft-cleanser', 'skincare', 'شوینده روزانه با حس تمیزی و لطافت.', 395000, None, 'cleanser.svg', True, True),
        ('رژ لب ولوت رز', 'velvet-lip-rose', 'makeup', 'رنگ رز ملایم با جلوه‌ای مخملی برای آرایش روزانه.', 430000, 490000, 'lipstick.svg', True, True),
        ('رژگونه سافت پئونی', 'soft-blush-peony', 'makeup', 'رژگونه با طیف صورتی گرم برای جلوه‌ای طبیعی.', 475000, None, 'blush.svg', False, True),
        ('ضدآفتاب دیلی SPF 50', 'daily-spf50', 'skincare', 'ضدآفتاب روزانه. روش مصرف و میزان محافظت را از اطلاعات محصول بررسی کنید.', 610000, None, 'sunscreen.svg', True, False),
        ('روغن مراقبتی گلدن', 'golden-care-oil', 'bodycare', 'روغن مراقبتی برای تکمیل آیین رسیدگی به پوست بدن.', 560000, None, 'oil.svg', False, True),
        ('میست رز', 'rose-mist', 'fragrance', 'میست خوش‌بو با حال‌وهوای لطیف گل رز.', 380000, None, 'mist.svg', False, True),
    ]
    for name, slug, cat, desc, price, old_price, image, featured, new in demo:
        Product.objects.get_or_create(slug=slug, defaults={
            'name': name, 'category': categories[cat], 'description': desc,
            'price': price, 'old_price': old_price, 'image_url': '/static/images/products/' + image,
            'is_featured': featured, 'is_new': new, 'is_available': True,
        })


def unseed_catalog(apps, schema_editor):
    Product = apps.get_model('products', 'Product')
    Category = apps.get_model('products', 'Category')
    Product.objects.filter(slug__in=['glow-serum','daily-cream','soft-cleanser','velvet-lip-rose','soft-blush-peony','daily-spf50','golden-care-oil','rose-mist']).delete()
    Category.objects.filter(slug__in=['skincare','makeup','bodycare','fragrance']).delete()


class Migration(migrations.Migration):
    dependencies = [('products', '0001_initial')]
    operations = [
        migrations.AlterField(
            model_name='product', name='image_url',
            field=models.CharField(blank=True, max_length=500, verbose_name='مسیر یا لینک تصویر جایگزین'),
        ),
        migrations.RunPython(seed_catalog, unseed_catalog),
    ]
