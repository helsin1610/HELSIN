"""One-time, verified transfer of the legacy SQLite data into the configured (PostgreSQL) database.

``manage.py migrate`` only creates the *schema*; it does not copy existing rows.  This command:

1. brings a COPY of the legacy SQLite file up to the current schema (the original file is never modified),
2. copies users, catalog and orders into the target database preserving primary keys,
3. resets the PostgreSQL id sequences,
4. verifies row counts, relationships, prices, stock and order totals, and prints a report.

Usage::

    python manage.py migrate_sqlite_to_postgres --source db.sqlite3
"""
import hashlib
import shutil
import sqlite3
import tempfile
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.management import BaseCommand, CommandError, call_command
from django.db import connection, connections, transaction

# Copy order matters: parents before children.
COPY_MODELS = [
    'auth.User',
    'products.Brand', 'products.Category', 'products.Product',
    'products.Coupon', 'products.Order', 'products.OrderItem',
]
SEED_SLUGS = {'glow-serum', 'daily-cream', 'soft-cleanser', 'velvet-lip-rose', 'soft-blush-peony',
              'daily-spf50', 'golden-care-oil', 'rose-mist'}


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


class Command(BaseCommand):
    help = 'Copy legacy SQLite data into the default database (PostgreSQL) and verify the result.'

    def add_arguments(self, parser):
        parser.add_argument('--source', default=str(settings.BASE_DIR / 'db.sqlite3'), help='Path of the legacy SQLite file.')
        parser.add_argument('--backup-dir', default=str(settings.BASE_DIR / 'backups'), help='Where the verified backup copy is stored.')
        parser.add_argument('--force', action='store_true', help='Allow loading into a target that already contains users or orders.')

    # ------------------------------------------------------------------ main
    def handle(self, *args, **options):
        source = Path(options['source']).resolve()
        if not source.exists():
            raise CommandError(f'Source database not found: {source}')
        target = connections['default']
        if target.vendor == 'sqlite':
            raise CommandError('The default database is SQLite. Set HELSIN_DB_ENGINE=postgres first.')

        User = get_user_model()
        if not options['force'] and (User.objects.exists() or apps.get_model('products.Order').objects.exists()):
            raise CommandError('Target database already has users or orders. Aborting to avoid mixing data (use --force to override).')

        backup = self._backup(source, Path(options['backup_dir']))
        work_copy = self._migrated_copy(backup)
        try:
            counts_before = self._source_counts(work_copy)
            # Copy + sequence reset + verification form ONE transaction: if verification fails, nothing is kept.
            with transaction.atomic(using='default'):
                self._transfer(work_copy)
                self._reset_sequences()
                self._verify(work_copy, counts_before)
        finally:
            shutil.rmtree(work_copy.parent, ignore_errors=True)
        self.stdout.write(self.style.SUCCESS(f'Done. Original SQLite file untouched: {source}'))

    # ------------------------------------------------------------------ steps
    def _backup(self, source, backup_dir):
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f'{source.stem}.pre-postgres.sqlite3'
        shutil.copy2(source, backup)
        if file_sha256(source) != file_sha256(backup):
            raise CommandError('Backup checksum mismatch.')
        self.stdout.write(f'[1/5] Backup created and checksum-verified: {backup}')
        return backup

    def _migrated_copy(self, backup):
        """Upgrade a throw-away copy of the backup to the current schema so every column exists."""
        tmp_dir = Path(tempfile.mkdtemp(prefix='helsin_legacy_'))
        copy_path = tmp_dir / 'legacy.sqlite3'
        shutil.copy2(backup, copy_path)
        connections.databases['legacy_sqlite']['NAME'] = str(copy_path)
        connections['legacy_sqlite'].close()
        call_command('migrate', database='legacy_sqlite', verbosity=0, interactive=False)
        self.stdout.write('[2/5] Legacy copy upgraded to the current schema (original file untouched).')
        return copy_path

    def _source_counts(self, path):
        with sqlite3.connect(path) as db:
            return {label: db.execute(f'select count(*) from "{self._table(label)}"').fetchone()[0] for label in COPY_MODELS}

    @staticmethod
    def _table(label):
        return apps.get_model(label)._meta.db_table

    def _transfer(self, work_copy):
        target = 'default'
        # The target only contains the demo catalog inserted by migrations 0002 / 0006; replace it with the source rows.
        Product = apps.get_model('products.Product')
        Category = apps.get_model('products.Category')
        Brand = apps.get_model('products.Brand')
        if Product.objects.using(target).exclude(slug__in=SEED_SLUGS).exists():
            raise CommandError('Target catalog contains non-seed products; refusing to overwrite.')
        Product.objects.using(target).all().delete()
        Category.objects.using(target).all().delete()
        Brand.objects.using(target).all().delete()

        for label in COPY_MODELS:
            model = apps.get_model(label)
            rows = list(model.objects.using('legacy_sqlite').order_by('pk'))
            for row in rows:
                row._state.adding = True
            model.objects.using(target).bulk_create(rows)
            self.stdout.write(f'      copied {len(rows):>3} row(s) -> {label}')

        self._copy_admin_log()
        self.stdout.write('[3/5] Rows copied with primary keys preserved.')

    def _copy_admin_log(self):
        """Admin log rows reference content types by id; map them through (app_label, model)."""
        LogEntry = apps.get_model('admin.LogEntry')
        mapping = {}
        for ct in ContentType.objects.using('legacy_sqlite').all():
            try:
                mapping[ct.pk] = ContentType.objects.using('default').get(app_label=ct.app_label, model=ct.model).pk
            except ContentType.DoesNotExist:
                mapping[ct.pk] = None
        entries = []
        for entry in LogEntry.objects.using('legacy_sqlite').order_by('pk'):
            entry.content_type_id = mapping.get(entry.content_type_id)
            entry._state.adding = True
            entries.append(entry)
        LogEntry.objects.using('default').bulk_create(entries)
        self.stdout.write(f'      copied {len(entries):>3} row(s) -> admin.LogEntry (content types remapped)')

    def _reset_sequences(self):
        models = [apps.get_model(label) for label in COPY_MODELS] + [apps.get_model('admin.LogEntry')]
        statements = connection.ops.sequence_reset_sql(self.style, models)
        with connection.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)
        self.stdout.write('[4/5] PostgreSQL id sequences reset.')

    def _verify(self, work_copy, counts_before):
        problems = []
        with sqlite3.connect(work_copy) as src:
            src.row_factory = sqlite3.Row
            for label in COPY_MODELS:
                model = apps.get_model(label)
                got = model.objects.using('default').count()
                if got != counts_before[label]:
                    problems.append(f'{label}: source {counts_before[label]} != target {got}')

            Product = apps.get_model('products.Product')
            for row in src.execute('select id, slug, price, old_price, stock, is_available, category_id from products_product'):
                product = Product.objects.using('default').get(pk=row['id'])
                if (product.slug, int(product.price), product.stock, product.is_available, product.category_id) != \
                        (row['slug'], row['price'], row['stock'], bool(row['is_available']), row['category_id']):
                    problems.append(f'product {row["id"]} differs after transfer')
                if (product.old_price is None) != (row['old_price'] is None) or \
                        (row['old_price'] is not None and int(product.old_price) != row['old_price']):
                    problems.append(f'product {row["id"]} old_price differs')

            Order = apps.get_model('products.Order')
            OrderItem = apps.get_model('products.OrderItem')
            for row in src.execute('select id, user_id, status, total_price from products_order'):
                order = Order.objects.using('default').get(pk=row['id'])
                items_total = sum(i.unit_price * i.quantity for i in OrderItem.objects.using('default').filter(order=order))
                if (order.user_id, order.status, int(order.total_price)) != (row['user_id'], row['status'], row['total_price']):
                    problems.append(f'order {row["id"]} differs after transfer')
                if int(items_total) != int(order.total_price):
                    problems.append(f'order {row["id"]}: items total {items_total} != order total {order.total_price}')

            # relational integrity (PostgreSQL also enforces this with real foreign keys)
            orphans = OrderItem.objects.using('default').exclude(order__in=Order.objects.using('default').all()).count()
            if orphans:
                problems.append(f'{orphans} orphan order items')

        if problems:
            for problem in problems:
                self.stderr.write(self.style.ERROR('  ✗ ' + problem))
            raise CommandError('Verification FAILED; the transaction is rolled back and no data was kept in the target.')
        self.stdout.write(self.style.SUCCESS('[5/5] Verification passed: row counts, product prices/stock, order totals and relationships match.'))
        for label in COPY_MODELS:
            self.stdout.write(f'      {label:<20} source={counts_before[label]:>3}  target={apps.get_model(label).objects.using("default").count():>3}')
