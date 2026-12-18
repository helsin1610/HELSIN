# راه‌اندازی، اجرا و نگهداری

## ۱. پیش‌نیازها
| مورد | نسخه |
|---|---|
| Python | ۳.۱۰ تا ۳.۱۳ (آزموده‌شده: 3.13.17) |
| PostgreSQL | ۱۴ به بالا (آزموده‌شده: 17.11) |
| مرورگر | هر مرورگر امروزی؛ برای تست UI: Microsoft Edge یا Chrome |

## ۲. نصب (ویندوز / PowerShell)
```powershell
cd HELSIN_Django_Complete
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### PostgreSQL
**روش الف — نصب‌کنندهٔ رسمی** (پیشنهاد برای کامپیوتر خودتان): از postgresql.org نصب کنید، سپس در `psql` (کاربر `postgres`):
```sql
CREATE ROLE helsin_app LOGIN CREATEDB PASSWORD 'یک-رمز-قوی';
CREATE DATABASE helsin OWNER helsin_app ENCODING 'UTF8' TEMPLATE template0;
```
(`CREATEDB` برای ساخت پایگاه آزمون هنگام `manage.py test` لازم است.)

**روش ب — باینری قابل‌حمل (روشی که در این پروژه استفاده شد):** فایل zip باینری‌های PostgreSQL را از EDB (لینک‌شده از postgresql.org) استخراج کنید و:
```powershell
initdb -D pgdata -U postgres -E UTF8 --auth=scram-sha-256 --pwfile=admin.pw
# در pgdata\postgresql.conf:  port = 5433  و  listen_addresses = '127.0.0.1'
pg_ctl -D pgdata -l pg.log start
```
سپس همان دو دستور SQL بالا (با `-p 5433`).

### تنظیمات محیط
```powershell
copy .env.example .env      # سپس مقادیر را پر کنید؛ .env هرگز commit نمی‌شود
```
متغیرها: `HELSIN_DEBUG`، `HELSIN_SECRET_KEY`، `HELSIN_ALLOWED_HOSTS`، `HELSIN_DB_*`، `HELSIN_AGENT_PROVIDER` (`local` پیش‌فرض)، `HELSIN_AGENT_API_KEY`، `HELSIN_SANDBOX_PAYMENT`. کلید مخفی بسازید:
```powershell
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

### ساخت جداول، دادهٔ نمونه، کاربر مدیر
```powershell
python manage.py migrate
python manage.py migrate_sqlite_to_postgres --source db.sqlite3   # فقط اگر دادهٔ قدیمی SQLite دارید (docs/POSTGRESQL_MIGRATION.md)
python manage.py seed_demo_data                                    # برندهای راستی‌آزمایی‌شده + مشخصات/کوپن نمونه (قابل تکرار)
python manage.py createsuperuser
python manage.py runserver
```
سایت: http://127.0.0.1:8000/ · مدیریت: `/admin/` · داشبورد: `/manage/dashboard/` · دستیار: `/assistant/`

## ۳. بررسی سلامت (دستورهای سازنده)
```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --check
python manage.py test                       # 325 آزمون، روی PostgreSQL
$env:HELSIN_DB_ENGINE="sqlite"; python manage.py test   # پیکربندی اضافی (۸ آزمون قفل سطری skip می‌شود)
$env:HELSIN_DEBUG="0"; $env:HELSIN_SECRET_KEY="…"; python manage.py check --deploy
```

## ۴. مدیریت روزانه (پنل `/admin/`)
| کار | مسیر |
|---|---|
| افزودن/ویرایش محصول | محصولات ← فیلدهای SKU، برند، قیمت، قیمت قبلی، **مشخصات** (هر خط «ویژگی: مقدار»)، گالری، فعال/غیرفعال (تغییر موجودی در گردش موجودی ثبت می‌شود) |
| فعال/غیرفعال گروهی | انتخاب محصولات ← عملیات «فعال/غیرفعال کردن» |
| سفارش‌ها | تغییر وضعیت فقط با عملیات «در حال آماده‌سازی / ارسال‌شده / تکمیل‌شده / لغو» (گذارهای مجاز را سرویس بررسی می‌کند؛ لغو موجودی و کوپن را برمی‌گرداند) |
| کوپن | کوپن‌ها ← نوع، مقدار، حداقل مبلغ، سقف، ظرفیت کل، ظرفیت هر کاربر، بازهٔ اعتبار |
| تأیید نظرها | نظرات ← «تأیید / رد نظرهای انتخاب‌شده» |
| گزارش | `/manage/dashboard/` (فقط کارمند) |

## ۵. پشتیبان‌گیری و بازیابی
```powershell
.\scripts\backup_postgres.ps1 -PgBin "C:\path\to\pgsql\bin"            # ← backups\helsin-<زمان>.dump
.\scripts\restore_postgres.ps1 -Dump backups\helsin-….dump -TargetDb helsin_restored -PgBin "…"
```
بازیابی روی پایگاه زنده بدون `-AllowLive` رد می‌شود. پیشنهاد: پشتیبان روزانه با Task Scheduler و نگهداری خارج از پوشهٔ پروژه.

## ۶. استقرار تولیدی (توصیه‌ها)
* `HELSIN_DEBUG=0`، کلید مخفی قوی، `HELSIN_ALLOWED_HOSTS`، HTTPS (پروکسی معکوس با `X-Forwarded-Proto`).
* وب‌سرور WSGI (مثل Gunicorn/Waitress) + Nginx برای `/static/` (پس از `collectstatic`) و `/media/`؛ هدر کش طولانی برای فایل‌های ثابت.
* چند پردازه ← در `CACHES` کش مشترک (پایگاه داده `django.core.cache.backends.db` + `createcachetable`، یا Redis در صورت نیاز واقعی) برای محدودکنندهٔ نرخ.
* `CONN_MAX_AGE=60` و `CONN_HEALTH_CHECKS` فعال است.
* درگاه پرداخت واقعی: پیاده‌سازی `PaymentProvider` جدید (با **تأیید سمت سرور**) و `HELSIN_SANDBOX_PAYMENT=0`.

## ۷. ابزار تست رابط (اختیاری)
```powershell
python -m pip install -r requirements-dev.txt
python scripts\ui_workflow_check.py --base http://127.0.0.1:8001 --accounts demo_accounts.json --out docs\submission\screenshots
```
روی یک **پایگاه دمو جداگانه** اجرا کنید (راهنمای کامل: `docs/submission/HELSIN_Demo_Guide.md`).

## ۸. رفع اشکال رایج
| علامت | علت / راه‌حل |
|---|---|
| `connection refused` / `could not connect` | PostgreSQL روشن نیست یا پورت `.env` اشتباه است (`pg_ctl … status`) |
| `password authentication failed` | رمز `HELSIN_DB_PASSWORD` با نقش `helsin_app` یکی نیست |
| `permission denied to create database` هنگام تست | `ALTER ROLE helsin_app CREATEDB;` |
| `ImproperlyConfigured: HELSIN_SECRET_KEY must be set` | `DEBUG=0` بدون کلید؛ کلید را در `.env` بگذارید |
| فونت وزیر لود نمی‌شود | آفلاین بودن؛ سایت با فونت سیستم هم خوانا است |
| طول مسیر > ۲۶۰ نویسه در ویندوز | پروژه را در مسیر کوتاه (مثلاً `C:\HELSIN`) قرار دهید |
