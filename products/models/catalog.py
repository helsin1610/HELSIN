"""Catalog models: Brand, Category, Product, ProductImage."""
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import F, Q
from django.urls import reverse

from helsin.persian import normalize_persian
from products.images import optimize_field

from .base import money_field, validate_image_size

IMAGE_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp']


class Brand(models.Model):
    name = models.CharField('نام برند', max_length=100, unique=True)
    name_en = models.CharField('نام لاتین', max_length=100, blank=True)
    slug = models.SlugField('شناسه انگلیسی', unique=True, allow_unicode=True)
    country = models.CharField('کشور سازنده', max_length=60, default='ایران')
    description = models.TextField('توضیحات', blank=True)
    website = models.URLField('وب‌سایت رسمی', blank=True)
    logo = models.ImageField('لوگو', upload_to='brands/', blank=True, null=True,
                             validators=[FileExtensionValidator(IMAGE_EXTENSIONS), validate_image_size])
    data_source = models.CharField('منبع اطلاعات برند', max_length=300, blank=True,
                                   help_text='توضیح می‌دهد اطلاعات این برند از کجا آمده است.')
    is_active = models.BooleanField('فعال', default=True)

    class Meta:
        verbose_name = 'برند'
        verbose_name_plural = 'برندها'
        ordering = ['name']

    def __str__(self):
        return self.name


class Category(models.Model):
    name = models.CharField('نام دسته', max_length=100)
    slug = models.SlugField('شناسه انگلیسی', unique=True, allow_unicode=True)

    class Meta:
        verbose_name = 'دسته‌بندی'
        verbose_name_plural = 'دسته‌بندی‌ها'
        ordering = ['name']

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField('نام محصول', max_length=180)
    slug = models.SlugField('شناسه انگلیسی', unique=True, allow_unicode=True)
    category = models.ForeignKey(Category, verbose_name='دسته‌بندی', related_name='products', on_delete=models.PROTECT)
    brand = models.ForeignKey(Brand, verbose_name='برند', related_name='products', on_delete=models.PROTECT,
                              blank=True, null=True)
    sku = models.CharField('کد محصول (SKU)', max_length=40, unique=True, blank=True, null=True)
    description = models.TextField('توضیحات')
    manufacturer = models.CharField('سازنده', max_length=150, blank=True)
    specifications = models.JSONField('مشخصات', default=dict, blank=True,
                                      help_text='جفت‌های «ویژگی ← مقدار»، مثلاً حجم: ۳۰ میلی‌لیتر')
    # Money convention: `price` is the CURRENT SELLING price in toman; `old_price`, when set, is the
    # higher price before the discount (shown struck through).  See docs/MONEY_CONVENTION.md.
    price = money_field('قیمت (تومان)')
    old_price = money_field('قیمت قبلی (تومان)', blank=True, null=True)
    stock = models.PositiveIntegerField('تعداد موجودی', default=10)
    image = models.ImageField('تصویر محصول', upload_to='products/', blank=True, null=True,
                              validators=[FileExtensionValidator(IMAGE_EXTENSIONS), validate_image_size])
    image_url = models.CharField('مسیر یا لینک تصویر جایگزین', max_length=500, blank=True)
    image_alt = models.CharField('متن جایگزین تصویر', max_length=200, blank=True)
    related_products = models.ManyToManyField('self', verbose_name='محصولات مرتبط', blank=True, symmetrical=False)
    is_featured = models.BooleanField('محصول ویژه', default=False)
    is_new = models.BooleanField('تازه رسیده', default=False)
    is_available = models.BooleanField('فعال (قابل نمایش و خرید)', default=True)
    is_sample_data = models.BooleanField('داده نمونه (آزمایشی)', default=False,
                                         help_text='محصولات نمونه نباید به‌عنوان کالای واقعی ارائه شوند.')
    search_text = models.TextField(editable=False, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'محصول'
        verbose_name_plural = 'محصولات'
        ordering = ['-is_featured', '-created_at']
        indexes = [
            models.Index(fields=['is_available', 'category'], name='product_active_category_idx'),
            models.Index(fields=['is_available', 'price'], name='product_active_price_idx'),
            models.Index(fields=['-created_at'], name='product_created_idx'),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name='product_price_positive'),
            models.CheckConstraint(condition=Q(old_price__isnull=True) | Q(old_price__gt=F('price')),
                                   name='product_old_price_above_price'),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('products:detail', kwargs={'slug': self.slug})

    # ------------------------------------------------------------------ derived values
    @property
    def in_stock(self):
        return self.is_available and self.stock > 0

    @property
    def discount_percent(self):
        if self.old_price and self.old_price > self.price:
            return int((self.old_price - self.price) * 100 / self.old_price)
        return 0

    @property
    def image_src(self):
        if self.image:
            return self.image.url
        return self.image_url or ''

    @property
    def image_description(self):
        return self.image_alt or self.name

    def build_search_text(self):
        specs = ' '.join(f'{k} {v}' for k, v in (self.specifications or {}).items())
        parts = [self.name, self.description, self.sku or '', self.manufacturer, specs]
        if self.category_id:
            parts.append(self.category.name)
        if self.brand_id:
            parts.extend([self.brand.name, self.brand.name_en])
        return normalize_persian(' '.join(str(p) for p in parts if p))

    def save(self, *args, **kwargs):
        optimize_field(self, 'image')
        self.search_text = self.build_search_text()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'search_text' not in update_fields and \
                {'name', 'description', 'category', 'brand', 'specifications', 'sku', 'manufacturer'} & set(update_fields):
            kwargs['update_fields'] = list(update_fields) + ['search_text']
        super().save(*args, **kwargs)


class ProductImage(models.Model):
    product = models.ForeignKey(Product, verbose_name='محصول', related_name='gallery', on_delete=models.CASCADE)
    image = models.ImageField('تصویر', upload_to='products/gallery/',
                              validators=[FileExtensionValidator(IMAGE_EXTENSIONS), validate_image_size])
    alt_text = models.CharField('متن جایگزین', max_length=200, blank=True)
    sort_order = models.PositiveSmallIntegerField('ترتیب', default=0)

    class Meta:
        verbose_name = 'تصویر گالری'
        verbose_name_plural = 'گالری تصاویر'
        ordering = ['sort_order', 'id']

    def __str__(self):
        return f'{self.product.name} #{self.sort_order}'

    def save(self, *args, **kwargs):
        optimize_field(self, 'image')
        super().save(*args, **kwargs)
