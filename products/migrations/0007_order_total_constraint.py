"""Add the order-total consistency CHECK constraint once all existing rows satisfy it (see 0006)."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('products', '0006_backfill_existing_data')]
    operations = [
        migrations.AddConstraint(
            model_name='order',
            constraint=models.CheckConstraint(
                condition=models.Q(total_price=models.F('subtotal') - models.F('discount_total') + models.F('shipping_fee')),
                name='order_total_is_consistent'),
        ),
    ]
