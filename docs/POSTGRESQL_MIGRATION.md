# مهاجرت از SQLite به PostgreSQL (روش، نتیجه، بازیابی)

> `python manage.py migrate` فقط **ساختار** را در PostgreSQL می‌سازد؛ رکوردهای SQLite را منتقل **نمی‌کند**. برای همین یک دستور مدیریتی جداگانهٔ راستی‌آزماشده نوشته شد.

## وضعیت مبدأ (پیش از تغییر)
* پایگاه داده: SQLite (`db.sqlite3`)، SHA-256: `4391AF17AAE52331C526A02E599C9EAAD36370C236C14D20C868988F8301EF14`
* داده: ۲ کاربر (۱ مدیر)، ۴ دسته، ۸ محصول، ۱ سفارش با ۱ قلم، ۱ ورودی لاگ مدیریت.
* مجموع قیمت محصولات ۴٬۰۵۵٬۰۰۰ ، مجموع موجودی ۷۹، مبلغ سفارش ۶۱۰٬۰۰۰ تومان.

## روش (قدم‌به‌قدم)
```text
1) نصب PostgreSQL 17 و ساخت نقش/پایگاه داده  (docs/OPERATIONS.md)
2) python manage.py migrate                      ← ساخت ساختار روی PostgreSQL
3) python manage.py migrate_sqlite_to_postgres --source db.sqlite3
```
دستور `migrate_sqlite_to_postgres` (`products/management/commands/`) این مراحل را انجام می‌دهد:

1. **پشتیبان با بررسی هش**: کپی `backups/db.pre-postgres.sqlite3` و مقایسهٔ SHA-256 (اگر نخواند، متوقف می‌شود).
2. **ارتقای یک کپی** از SQLite به ساختار جدید با `migrate --database legacy_sqlite` (فایل اصلی دست‌نخورده می‌ماند و مهاجرت‌های `0005–0007` روی داده‌های واقعی قدیمی هم آزموده می‌شوند).
3. **نگهبان**: اگر PostgreSQL از قبل کاربر یا سفارش دارد، **متوقف می‌شود** (`--force` لازم است) تا داده قاطی نشود.
4. **کپی با حفظ کلید اصلی**: کاربر ← برند ← دسته ← محصول ← کوپن ← سفارش ← اقلام ← لاگ مدیریت (با نگاشت `content_type` از طریق `(app_label, model)`).
5. **بازنشانی sequenceها** (`setval`) تا رکوردهای بعدی با id تکراری برخورد نکنند.
6. **راستی‌آزمایی داخل همان تراکنش**: شمارش رکوردها، قیمت/موجودی هر محصول، وضعیت/مبلغ هر سفارش، جمع اقلام = مبلغ سفارش، نبود قلم یتیم. اگر ناسازگاری باشد **تراکنش برگردانده می‌شود** و هیچ‌چیز ذخیره نمی‌ماند.

## نتیجهٔ واقعی
اجرای روی پایگاه `helsin` (۱۳ آبان ۱۴۰۵ / 2026-11-04):
```text
auth.User 2→2 · Brand 1→1 · Category 4→4 · Product 8→8 · Coupon 0→0 · Order 1→1 · OrderItem 1→1 · LogEntry 1→1
Verification passed: row counts, product prices/stock, order totals and relationships match.
SHA-256 فایل SQLite پس از اجرا: بدون تغییر.
```
بررسی مستقل با `psql`: شمارش‌ها، قیمت‌ها (سرم ۶۸۵٬۰۰۰، قیمت قبلی ۷۹۰٬۰۰۰)، موجودی ضدآفتاب (۹ — منطبق با سفارش قبلی)، سفارش با شمارهٔ `HS-261018-000001` و `subtotal = total = 610000`، نوع ستون `numeric(14,0)`.

### تمرین (Rehearsal) تکرارپذیر
`scripts/rehearse_migration.ps1` همین روش را روی یک **پایگاه موقت** اجرا و با SQL مستقل مقایسه می‌کند (شمارش‌ها، Σقیمت، Σموجودی، Σمبلغ، قلم یتیم، تناقض مبلغ، رد شدن اجرای دوم، بدون تغییر ماندن فایل مبدأ) و گزارش را در `docs/submission/migration_rehearsal.log` می‌نویسد. نتیجه: **REHEARSAL PASSED**.

## اشکال‌هایی که حین مهاجرت پیدا و رفع شد
| اشکال | علت | رفع |
|---|---|---|
| مهاجرت داده `0006` روی SQLite ردیف‌ها را به‌روز نمی‌کرد | `Model.objects` به‌جای alias در حال مهاجرت از `default` (PostgreSQL) می‌خواند | استفاده از `schema_editor.connection.alias` و `.using(db)` |
| `FOR UPDATE cannot be applied to the nullable side of an outer join` | `select_related('brand')` + قفل | `select_for_update(of=('self',))` |

## داده‌هایی که منتقل نشدند و دلیل
* `django_session` (نشست‌های ورود): موقت است؛ کاربران دوباره وارد می‌شوند.
* `auth_permission`/`contenttypes`: خودکار با `migrate` ساخته می‌شوند.
* فایل‌های رسانه: در پروژهٔ اصلی تصویر آپلودی وجود نداشت (`image=''` برای هر ۸ محصول؛ تصاویر SVG در `static/` هستند).

## بازیابی (Recovery)
| وضعیت | اقدام |
|---|---|
| نیاز به بازگشت به SQLite | `HELSIN_DB_ENGINE=sqlite` و `db.sqlite3` اصلی (یا `backups/db.pre-postgres.sqlite3`) — فایل اصلی هرگز تغییر نکرده |
| خرابی PostgreSQL | `scripts/restore_postgres.ps1 -Dump backups\helsin-….dump -TargetDb helsin_restored` ← بررسی ← تغییر `HELSIN_DB_NAME` |
| پشتیبان‌گیری | `scripts/backup_postgres.ps1` (`pg_dump -Fc`). آزموده شد: بازیابی روی پایگاه جدید با همان تعداد کاربر/محصول/سفارش و همان مجموع مبلغ؛ بازیابی روی پایگاه زنده بدون `-AllowLive` رد می‌شود |

## حفظ تاریخچهٔ مهاجرت
مهاجرت‌های اصلی `0001–0004` **دست‌نخورده** ماندند. تغییرات در `0005` (ساختار)، `0006` (پر کردن داده‌های موجود) و `0007` (قید سازگاری مبلغ پس از پر شدن داده) اضافه شد؛ این تفکیک لازم بود چون ایجاد قید قبل از پر کردن داده روی سفارش قدیمی خطا می‌داد.
