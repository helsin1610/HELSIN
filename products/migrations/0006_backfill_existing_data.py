"""Data migration: bring rows created before the extension up to the new model shape.

It is idempotent and never deletes or rewrites existing prices, stock or customer data:

* every existing order gets ``subtotal = total_price`` (no discount / shipping existed) and an order number,
* every existing product gets the sample brand "HELSIN", a SKU, a search index and the sample-data flag,
  because the pre-existing catalog consists of demonstration products.
"""
from django.db import migrations

from helsin.persian import normalize_persian

HELSIN_BRAND = {
    'name': 'هلسین', 'name_en': 'HELSIN', 'slug': 'helsin', 'country': 'ایران',
    'description': 'برند نمونه و آموزشی فروشگاه HELSIN برای نمایش محصولات دمو.',
    'data_source': 'برند فرضی پروژه آموزشی HELSIN؛ نه یک برند واقعی بازار.',
}


def backfill(apps, schema_editor):
    db = schema_editor.connection.alias          # migrate the database that is actually being migrated
    Brand = apps.get_model('products', 'Brand')
    Product = apps.get_model('products', 'Product')
    Order = apps.get_model('products', 'Order')

    brand, _ = Brand.objects.using(db).get_or_create(slug=HELSIN_BRAND['slug'], defaults=HELSIN_BRAND)

    for product in Product.objects.using(db).select_related('category').order_by('pk'):
        changed = []
        if product.brand_id is None:
            product.brand = brand
            changed.append('brand')
        if not product.sku:
            product.sku = f'HS-{product.pk:04d}'
            changed.append('sku')
        if not product.is_sample_data:
            product.is_sample_data = True
            changed.append('is_sample_data')
        text = ' '.join(filter(None, [
            product.name, product.description, product.sku, product.category.name, brand.name, brand.name_en,
        ]))
        product.search_text = normalize_persian(text)
        changed.append('search_text')
        product.save(update_fields=changed, using=db)

    for order in Order.objects.using(db).order_by('pk'):
        changed = []
        if not order.order_number:
            order.order_number = f'HS-{order.created_at:%y%m%d}-{order.pk:06d}'
            changed.append('order_number')
        if order.subtotal == 0 and order.total_price > 0 and order.discount_total == 0 and order.shipping_fee == 0:
            order.subtotal = order.total_price
            changed.append('subtotal')
        if changed:
            order.save(update_fields=changed, using=db)


def noop(apps, schema_editor):
    """Nothing to undo: the added columns are removed by the reverse of 0005."""


class Migration(migrations.Migration):
    dependencies = [('products', '0005_catalog_orders_extension')]
    operations = [migrations.RunPython(backfill, noop)]
