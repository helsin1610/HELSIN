"""Reads the REAL database schema (PostgreSQL catalog) so documentation and diagrams cannot drift from the code.

Used by gen_docs_assets.py.  Run from the project root:  python scripts/db_introspect.py   (prints a summary)
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'helsin.settings')

import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402

TABLES = [
    'auth_user', 'products_category', 'products_brand', 'products_product', 'products_product_related_products',
    'products_productimage', 'products_coupon', 'products_couponredemption', 'products_order', 'products_orderitem',
    'products_orderstatushistory', 'products_payment', 'products_inventorymovement', 'engagement_favorite', 'engagement_review',
]


def fetch(sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def schema():
    """Return ``{table: {'columns': [...], 'constraints': [...], 'indexes': [...], 'fks': [...]}}``."""
    result = {}
    for table in TABLES:
        columns = fetch("""
            select c.column_name, c.data_type, c.character_maximum_length, c.numeric_precision, c.numeric_scale,
                   c.is_nullable, c.column_default
            from information_schema.columns c where c.table_schema='public' and c.table_name=%s order by c.ordinal_position""", [table])
        constraints = fetch("""
            select con.conname, con.contype, pg_get_constraintdef(con.oid)
            from pg_constraint con where con.conrelid = %s::regclass order by con.contype, con.conname""", [table])
        indexes = fetch("select indexname, indexdef from pg_indexes where schemaname='public' and tablename=%s order by indexname", [table])
        fks = fetch("""
            select att.attname, ref.relname, refatt.attname, con.conname
            from pg_constraint con
            join pg_class src on src.oid = con.conrelid
            join pg_class ref on ref.oid = con.confrelid
            join pg_attribute att on att.attrelid = con.conrelid and att.attnum = con.conkey[1]
            join pg_attribute refatt on refatt.attrelid = con.confrelid and refatt.attnum = con.confkey[1]
            where con.contype='f' and src.relname=%s order by att.attname""", [table])
        pks = {row[0].split('(')[-1].rstrip(')') for row in [(c[2],) for c in constraints if c[1] == 'p']}
        uniques = []
        for name, kind, definition in constraints:
            if kind == 'u':
                uniques.append(definition.split('(')[-1].rstrip(')'))
        for name, definition in indexes:
            if 'UNIQUE' in definition and '(' in definition and 'WHERE' not in definition and not name.endswith('_pkey'):
                uniques.append(definition.split('(')[1].split(')')[0])
        result[table] = {
            'columns': [{'name': c[0], 'type': _type(c), 'nullable': c[5] == 'YES', 'default': c[6]} for c in columns],
            'constraints': [{'name': n, 'kind': {'p': 'PRIMARY KEY', 'f': 'FOREIGN KEY', 'u': 'UNIQUE', 'c': 'CHECK'}.get(k, k), 'definition': d}
                            for n, k, d in constraints],
            'indexes': [{'name': n, 'definition': d} for n, d in indexes],
            'fks': [{'column': a, 'ref_table': t, 'ref_column': r, 'name': n} for a, t, r, n in fks],
            'pk': sorted(pks),
            'unique_columns': sorted({u.strip() for u in uniques if ',' not in u}),
        }
    return result


def _type(row):
    name, length, precision, scale = row[1], row[2], row[3], row[4]
    if name == 'character varying':
        return f'varchar({length})'
    if name == 'numeric':
        return f'numeric({precision},{scale})'
    if name == 'timestamp with time zone':
        return 'timestamptz'
    return {'integer': 'integer', 'bigint': 'bigint', 'boolean': 'boolean', 'text': 'text', 'jsonb': 'jsonb', 'smallint': 'smallint',
            'uuid': 'uuid', 'date': 'date'}.get(name, name)


if __name__ == '__main__':
    data = schema()
    for table, info in data.items():
        print(f'{table}: {len(info["columns"])} columns, {len(info["constraints"])} constraints, {len(info["indexes"])} indexes')
