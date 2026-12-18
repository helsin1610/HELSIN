# معماری نرم‌افزار HELSIN

![معماری](diagrams/architecture.png)

## ۱. نگاه کلی
HELSIN یک برنامهٔ **Django 5.2** (الگوی MTV) روی **PostgreSQL 17** است. پروژهٔ اصلی حفظ و گسترش داده شد؛ ساختار قبلی (`helsin/`، `products/`، `accounts/`، `templates/`، `static/`) باقی مانده و اپلیکیشن‌های جدید کنار آن اضافه شده‌اند.

| اپلیکیشن | مسئولیت | وضعیت |
|---|---|---|
| `helsin` | تنظیمات، URL اصلی، middleware امنیتی، ابزار فارسی (`persian.py`)، محدودکنندهٔ نرخ (`ratelimit.py`) | موجود + گسترش |
| `products` | کاتالوگ، سبد، سفارش، کوپن، موجودی، پرداخت (مدل‌ها + سرویس‌ها + selectorها + ادمین) | موجود + گسترش |
| `accounts` | ثبت‌نام / ورود / خروج | موجود + اصلاح امنیتی |
| `engagement` | علاقه‌مندی، مقایسه، نظرها و امتیاز | **جدید** |
| `agent` | دستیار هوشمند (ارکستریتور، ارائه‌دهنده‌ها، ابزارها، امنیت) | **جدید** |
| `dashboard` | داشبورد گزارش‌های مدیریتی (فقط کارمند) | **جدید** |
| `api` | API نسخهٔ ۱ با Django REST Framework | **جدید** |

## ۲. لایه‌ها و جریان یک درخواست
1. **Middleware** (`helsin/middleware.py` + Django): CSRF، نشست، احراز هویت، سرایند CSP و Permissions-Policy.
2. **View / API** (کنترلر نازک): فقط ورودی را می‌گیرد، به فرم/سریالایزر می‌دهد و سرویس را صدا می‌زند؛ هیچ قانون کسب‌وکاری در view نیست.
3. **اعتبارسنجی**: فرم‌های Django (`CheckoutForm`، `CatalogFilterForm`، …)، سریالایزرهای DRF، و برای دستیار اسکیمای آرگومان ابزار.
4. **سرویس‌ها** (`products/services/`): قوانین کسب‌وکار؛ تراکنش‌ها اینجا هستند.
5. **Selectorها** (`products/selectors.py`، `engagement/selectors.py`، `dashboard/selectors.py`): کوئری‌های خواندنی پیچیده، با زیرکوئری هم‌بسته (بدون N+1).
6. **مدل‌ها** (`products/models/`، `engagement/models.py`): ORM + قیود پایگاه داده.
7. **PostgreSQL**: قیود CHECK/UNIQUE/FK، ایندکس، قفل سطری و تراکنش.

نقطهٔ ترکیب وابستگی‌ها (*composition root*) فقط یک جاست: `products/services/__init__.py` (`build_order_service()` و …) و `agent/service.py` (`build_orchestrator()`). هرجا مشخص می‌شود کدام کلاس واقعی به کدام وصل شود، همین‌جاست.

## ۳. مدل‌های داده (خلاصه)
۱۵ جدول، ۷۴ قید، ۷۱ ایندکس — شرح کامل و نمودار در [`DATABASE.md`](DATABASE.md). مدل‌های اصلی: `Brand`, `Category`, `Product`, `ProductImage`, `Order`, `OrderItem`, `OrderStatusHistory`, `Coupon`, `CouponRedemption`, `InventoryMovement`, `Payment`, `Favorite`, `Review`.

![ERD](diagrams/erd_compact.png)

## ۴. سرویس‌ها (نمودار کلاس)
![کلاس‌های فروشگاه](diagrams/class_store.png)

| سرویس | کار | فایل |
|---|---|---|
| `SessionCart` | سبد در نشست؛ فقط `id → تعداد` ذخیره می‌شود | `products/services/cart.py` |
| `PricingService` | قیمت نهایی (جمع، تخفیف، ارسال، کل) فقط در سرور | `products/services/pricing.py` |
| `CouponService` | اعتبار، محدودیت‌ها، قفل، مصرف و بازگشت کوپن | `products/services/coupons.py` |
| `ShippingRegistry` | روش‌های ارسال (Strategy + Registry) | `products/services/shipping.py` |
| `InventoryService` | قفل سطری، کسر/بازگشت موجودی، دفتر گردش | `products/services/inventory.py` |
| `OrderService` | ثبت سفارش اتمیک، تغییر وضعیت، لغو | `products/services/orders.py` |
| `PaymentService` | پرداخت Sandbox، تأیید امضاشده، بازپرداخت | `products/services/payments.py` |
| `ReviewService / FavoriteService / CompareList` | نظرات، علاقه‌مندی‌ها، مقایسه | `engagement/services.py` |

## ۵. نمودارهای رفتاری
![Use Case](diagrams/use_case.png)

![ثبت سفارش](diagrams/sequence_checkout.png)

## ۶. فناوری‌ها و دلیل انتخاب
| فناوری | دلیل |
|---|---|
| Python 3.13 + Django 5.2 | ادامهٔ پروژهٔ موجود؛ ORM، مدیریت، فرم، CSRF و احراز هویت پخته؛ پشتیبانی بلندمدت (LTS) |
| PostgreSQL 17 | تراکنش و قفل سطری واقعی (`SELECT … FOR UPDATE`)، قیود CHECK، `numeric` دقیق، ایندکس جزئی، Collation فارسی (ICU `fa-IR`) |
| psycopg 3 | درایور PostgreSQL که Django 5.2 پشتیبانی می‌کند |
| Django REST Framework | API با سریالایزر، صفحه‌بندی، Throttle و مجوز استاندارد |
| HTML/CSS/JS خالص | حفظ هویت بصری فعلی؛ بدون وابستگی فرانت‌اند؛ CSP سخت‌گیرانه (بدون script درون‌خطی) |
| Pillow | اعتبارسنجی و بهینه‌سازی تصویر آپلودی |
| Playwright + Edge | تست رابط واقعی و گرفتن تصویر برای گزارش (ابزار توسعه، نه اجرای فروشگاه) |

> **عمداً استفاده نشده:** Redis، Celery، microservice. هیچ نیاز واقعی‌ای در مقیاس این پروژه نبود؛ محدودکنندهٔ نرخ با کش حافظه (و در صورت چندپردازنده‌ای، کش پایگاه داده) کفایت می‌کند و ارسال ایمیل/پیامک وجود ندارد.

## ۷. چیدمان پوشه‌ها
```
HELSIN_Django_Complete/
├─ helsin/            تنظیمات، urls، middleware، persian.py، ratelimit.py
├─ products/          models/ services/ selectors.py forms.py views.py admin.py images.py tests/ management/
├─ accounts/          ورود/ثبت‌نام
├─ engagement/        علاقه‌مندی، مقایسه، نظرات
├─ agent/             orchestrator.py providers/ tools/ security.py nlu.py conversation.py views.py tests/
├─ dashboard/         selectors.py views.py
├─ api/               serializers.py views.py urls.py
├─ templates/ static/ قالب‌ها و دارایی‌ها
├─ tests/             تست‌های مشترک (فارسی‌سازی، Rate limit، تعداد کوئری)
├─ scripts/           پشتیبان‌گیری، بازیابی، تمرین مهاجرت، تولید نمودار، تست UI
└─ docs/              مستندات
```
