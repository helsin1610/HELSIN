# طرح آزمون پروژه HELSIN (نسخهٔ اجرا‌شده)

طرح دستی اولیهٔ ۱۰ مورد (T01–T10) حفظ شد و اکنون **هر مورد یک آزمون خودکار واقعی** دارد. نتیجهٔ اجرا: [`submission/TEST_REPORT.md`](submission/TEST_REPORT.md).

| شناسه | آزمون | نتیجهٔ مورد انتظار | آزمون خودکار |
|---|---|---|---|
| T01 | باز کردن صفحهٔ اصلی | پاسخ موفق، نمایش محصولات | `test_original_store::test_home_returns_success` |
| T02 | جست‌وجوی نام محصول | نتایج مرتبط | `test_original_store::test_catalog_search`، `CatalogTests::test_search_normalises_persian_variants_and_digits` |
| T03 | فیلتر دسته‌بندی | محصولات همان دسته | `CatalogTests::test_filters` |
| T04 | باز کردن محصول ناموجود/غیرفعال | ۴۰۴ | `DetailPageTests::test_inactive_product_is_404` |
| T05 | افزودن به سبد با POST | تعداد سبد افزایش و پیام موفقیت | `test_original_store::test_add_to_cart`، `CartViewTests::test_add_update_remove_flow` |
| T06 | تعداد صفر | حذف قلم | `SessionCartTests::test_set_quantity_validates_against_stock_and_zero_removes` |
| T07 | تسویه بدون ورود | هدایت به ورود | `test_original_store::test_checkout_requires_login` |
| T08 | ثبت سفارش با داده معتبر | Order/OrderItem ایجاد، موجودی کم، سبد خالی | `test_original_store::test_checkout_creates_order_and_reduces_stock`، `CheckoutFlowTests::test_successful_checkout_clears_cart_and_redirects_to_success` |
| T09 | مشاهدهٔ سفارش کاربر دیگر | ۴۰۴ | `test_original_store::test_order_is_private_to_owner`، `OrderAccessControlTests::test_other_user_gets_404_everywhere` |
| T10 | تغییر وضعیت سفارش توسط مدیر | وضعیت جدید فقط در گذارهای مجاز | `StaffOnlyTests::test_staff_can_change_order_status_via_admin_action_but_only_validly`، `StatusTransitionTests` |

## موارد اضافه
| شناسه | آزمون | آزمون خودکار |
|---|---|---|
| T11 | Overselling با دو خریدار هم‌زمان | `ConcurrentCheckoutTests::test_last_unit_cannot_be_sold_twice` |
| T12 | دوبار ارسال فرم تسویه | `test_double_submit_with_same_token_creates_one_order` |
| T13 | قیمت دستکاری‌شده | `test_tampered_expected_total_is_rejected` |
| T14 | کوپن منقضی/پرمصرف/نامعتبر | `CouponValidationTests` |
| T15 | لغو سفارش ← بازگشت موجودی و کوپن | `CancelTests` |
| T16 | تأیید پرداخت با امضای جعلی | `PaymentTests::test_forged_or_missing_signature_never_marks_paid` |
| T17 | علاقه‌مندی بدون تکرار؛ مقایسه حداکثر ۴ | `FavoriteTests`، `CompareTests` |
| T18 | نظر: HTML پاک می‌شود، تأیید مدیر لازم است | `ReviewTests`، `ReviewViewTests` |
| T19 | داشبورد فقط کارمند | `DashboardAccessTests` |
| T20 | دستیار: ابزار غیرمجاز، سفارش دیگران، Injection | `ToolAuthorizationTests`، `InjectionContainmentTests` |
| T21 | API: مجوزها و جداسازی سفارش | `api/tests/test_api.py` |
| T22 | بدون N+1 | `tests/test_query_counts.py` |
| T23 | مهاجرت SQLite→PostgreSQL | `scripts/rehearse_migration.ps1` (گزارش: `submission/migration_rehearsal.log`) |
| T24 | جریان کامل در مرورگر واقعی | `scripts/ui_workflow_check.py` (۳۱/۳۱) |
