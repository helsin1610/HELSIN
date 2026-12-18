# راهبرد و ساختار آزمون

نتایج واقعی اجرا (تاریخ، تعداد، گذشته/ناموفق/رد‌شده) در [`submission/TEST_REPORT.md`](submission/TEST_REPORT.md) ثبت شده‌اند. این سند فقط روش و نگاشت آزمون‌ها به الزامات را توضیح می‌دهد.

## ۱. اجرا
```powershell
python manage.py test                      # همهٔ آزمون‌ها روی پایگاه داده‌ای که .env تعیین می‌کند (PostgreSQL)
python manage.py test products.tests.test_orders -v 2
$env:HELSIN_DB_ENGINE="sqlite"; python manage.py test      # پیکربندی اضافی
python scripts\ui_workflow_check.py …      # آزمون رابط واقعی (Edge + Playwright) روی سرور دمو
.\scripts\rehearse_migration.ps1           # تمرین مهاجرت SQLite→PostgreSQL
```
آزمون‌ها روی PostgreSQL **واقعی** اجرا می‌شوند (پایگاه موقت `test_helsin` ساخته و پس از اجرا حذف می‌شود).

## ۲. نگاشت به الزامات
### آزمون واحد (Unit)
| الزام | فایل | نمونه |
|---|---|---|
| محاسبهٔ قیمت | `products/tests/test_pricing.py` | `PricingServiceTests` |
| تخفیف‌ها (استراتژی‌ها، سقف، گرد کردن) | همان | `DiscountStrategyTests` |
| اعتبارسنجی کوپن | همان | `CouponValidationTests` |
| ارسال | همان | `ShippingTests` |
| اعتبارسنجی موجودی / سبد | `products/tests/test_cart.py` | `SessionCartTests` |
| قوانین سفارش (گذار وضعیت، لغو) | `products/tests/test_orders.py` | `StatusTransitionTests`، `CancelTests` |
| فارسی‌سازی (ی/ک/ارقام/ZWNJ) و پول | `tests/test_persian.py` | |
| اعتبارسنجی ورودی Agent | `agent/tests/test_nlu_and_security.py` | `UserInputTests`، `SchemaValidationTests` |
| درک بودجه/قصد (فارسی) | همان | `BudgetTests`، `IntentTests` |
| توصیه محصول | `agent/tests/test_agent_integration.py` | `LocalDemoAgentTests` |

### آزمون یکپارچگی (Integration)
| الزام | فایل |
|---|---|
| اتصال PostgreSQL و قیود جدول‌ها | `products/tests/test_constraints.py` (همهٔ آزمون‌ها روی PostgreSQL اجرا می‌شوند) |
| ثبت سفارش، snapshot، دفتر موجودی | `test_orders.py::PlaceOrderTests` |
| مصرف کوپن، محدودیت‌ها | `PlaceOrderTests`، `test_pricing.py` |
| لغو سفارش، بازگشت موجودی و کوپن، بازپرداخت | `CancelTests`، `PaymentTests` |
| جریان HTTP (سبد، تسویه، پرداخت Sandbox) | `test_views.py::CheckoutFlowTests`، `SandboxPaymentHttpTests` |
| مجوزهای API | `api/tests/test_api.py` |
| ابزارهای Agent و پاسخ به قطعی سرویس | `test_agent_integration.py` |
| پرسش‌های بدون N+1 | `tests/test_query_counts.py` (تعداد کوئری با افزایش ردیف‌ها ثابت می‌ماند) |
| بهینه‌سازی تصویر | `products/tests/test_images.py` |

### آزمون امنیتی
| ادعا | آزمون |
|---|---|
| کاربر به سفارش دیگران دسترسی ندارد (وب، API، Agent) | `OrderAccessControlTests`، `OrderApiTests`، `ToolAuthorizationTests`، `test_order_status_via_chat_is_scoped_to_logged_in_user` |
| کاربر عادی عملیات مدیریتی نمی‌تواند | `StaffOnlyTests`، `DashboardAccessTests`، `test_customer_cannot_use_moderation` |
| قیمت دستکاری‌شده در مرورگر رد می‌شود | `test_browser_supplied_price_fields_are_ignored`، `test_tampered_expected_total_is_rejected` |
| تعداد نامعتبر / فراتر از موجودی | `test_cart.py`، `PlaceOrderTests.test_overselling_is_rejected…` |
| Overselling با درخواست‌های هم‌زمان | `test_concurrency.py` (۸ آزمون چندنخی) |
| کوپن نامعتبر/منقضی/پرمصرف | `CouponValidationTests`، `test_concurrency.py` |
| درخواست تکراری، خرید/کسر دوباره نمی‌کند | `test_double_submit_with_same_token_creates_one_order`، `test_same_idempotency_key_creates_exactly_one_order` |
| Agent ابزار غیرمجاز نمی‌تواند | `test_unknown_or_dangerous_tool_names_are_refused`، `test_registry_refuses_to_register_a_write_tool` |
| XSS / Injection | `test_stored_xss_payload_is_neutralised_on_page`، `test_malicious_description_is_escaped`، `InjectionContainmentTests` |
| Open redirect، Brute force، CSRF | `AccountSecurityTests`، `test_csrf_is_enforced` |

### آزمون رابط (UI)
* **Django Test Client** (سریع): صفحهٔ اصلی، کاتالوگ، جزئیات، ثبت‌نام/ورود، سبد، تسویه، سفارش‌ها، ادمین، جست‌وجو/فیلتر، علاقه‌مندی/مقایسه، نظرها، چت.
* **مرورگر واقعی** (`scripts/ui_workflow_check.py`): ۳۱ بررسی روی Edge — جریان کامل مهمان ← ورود ← سبد ← کوپن ← تسویه ← پرداخت Sandbox ← سفارش‌ها ← علاقه‌مندی ← دستیار (کارت، مقایسه، وضعیت سفارش، بازنشانی) ← ویجت شناور (`Esc`) ← جلوگیری از دسترسی مشتری به داشبورد/ادمین ← داشبورد/ادمین برای کارمند ← موبایل (منو، بدون اسکرول افقی) ← بارگذاری واقعی تصاویر ← بدون خطای کنسول JavaScript.

## ۳. اصول
* پایگاه داده **واقعی**، نه Mock، برای هرچه به تراکنش/قید مربوط است.
* Mock فقط جایی که سرویس خارجی وجود دارد (انتقال HTTP مدل زبانی).
* هیچ آزمون ناموفقی حذف نشد؛ تنها یک ادعای آزمون اصلی (`total_price == 250000`) تغییر کرد، چون رفتار عمداً عوض شد (هزینهٔ ارسال اضافه شد) — در `docs/CHANGELOG.md` و سرفایل `test_original_store.py` ثبت است.
* هر باگی که آزمون آشکار کرد در گزارش آمده است (قفل outer join، alias مهاجرت، شرط رقابتی idempotency، رتبه‌بندی جست‌وجوی تقریبی، …).

## ۴. آنچه آزموده **نشده** است
* مدل زبانی واقعی (کلید در دسترس نبود).
* درگاه پرداخت واقعی (وجود ندارد).
* بار (Load/Stress) و کارایی در ترافیک بالا.
* سازگاری با مرورگرهای قدیمی/Safari؛ فقط Edge (Chromium) آزموده شد.
* دسترس‌پذیری با ابزار خودکار (axe) یا صفحه‌خوان واقعی — فقط رعایت معنای HTML، `aria-*`، فوکوس و برچسب‌ها.
