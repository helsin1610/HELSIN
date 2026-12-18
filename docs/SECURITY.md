# امنیت برنامه

## ۱. یافته‌های ممیزی اولیه (قبل از تغییر) و اقدام
| # | مشکل در نسخهٔ اصلی | شدت | اقدام |
|---|---|---|---|
| 1 | `SECRET_KEY` ثابت و `django-insecure-…` در کد | بالا | از `HELSIN_SECRET_KEY` محیط خوانده می‌شود؛ با `DEBUG=0` و بدون کلید برنامه **اجرا نمی‌شود** (آزموده شد) |
| 2 | `DEBUG = True` ثابت | بالا | از محیط؛ پیش‌فرض کد `False` |
| 3 | `AUTH_PASSWORD_VALIDATORS = []` (هر رمز پذیرفته می‌شد) | بالا | چهار اعتبارسنج پیش‌فرض Django (حداقل ۸ نویسه، رمز رایج، فقط عددی، شباهت به نام کاربری) |
| 4 | **Open Redirect** در ورود: `redirect(request.GET.get('next'))` | متوسط | `url_has_allowed_host_and_scheme`؛ آدرس خارجی یا `//evil` به صفحهٔ اصلی می‌رود (تست `test_login_redirects_only_to_safe_next`) |
| 5 | ورود بدون محدودیت تلاش (Brute force) | متوسط | ۱۰ تلاش/۵ دقیقه برای هر IP، ثبت‌نام ۵/ساعت |
| 6 | ایمیل ثبت‌نام **ذخیره نمی‌شد** (`user.email=…` بدون `save()`) | کم (باگ) | `save(commit=False)` + `save()` |
| 7 | `cart_update` تعداد بیشتر از موجودی را می‌پذیرفت | متوسط | اعتبارسنجی موجودی در `SessionCart.set_quantity` |
| 8 | سفارش بدون Idempotency (ثبت تکراری با دوبار کلیک) | متوسط | کلید یکتا + قید پایگاه داده |
| 9 | `check --deploy`: ۶ هشدار | متوسط | هنگام `DEBUG=0` همه فعال می‌شوند ← **۰ هشدار** |
| 10 | بدون CSP / Permissions-Policy | کم | middleware سرایند |
| 11 | قفل سطری روی SQLite بی‌اثر بود (Overselling ممکن) | بالا | PostgreSQL + `select_for_update` + قیود |

## ۲. کنترل‌ها بر اساس خطر
| خطر | کنترل |
|---|---|
| **CSRF** | `CsrfViewMiddleware` برای همهٔ POSTها؛ API با SessionAuthentication (CSRF اجباری برای کاربر وارد)؛ تست `test_post_without_csrf_token_is_rejected`، `test_csrf_is_enforced` |
| **XSS** | قالب‌های Django خودکار escape می‌کنند؛ نظرها و توضیحات از `strip_tags` عبور می‌کنند (دو لایه)؛ رابط دستیار از `textContent` استفاده می‌کند؛ CSP `script-src 'self'` و **بدون هیچ script/handler درون‌خطی** (تست `test_storefront_pages_contain_no_inline_script_or_handlers`) |
| **SQL Injection** | فقط ORM و پارامتر؛ ورودی جست‌وجو فقط رشتهٔ `contains` است (تست `test_sql_injection_text_is_just_a_search_word`)؛ آرگومان ابزارها قبل از اجرا با اسکیما اعتبارسنجی می‌شوند |
| **احراز هویت / مجوز** | `login_required` برای سفارش، پرداخت، علاقه‌مندی؛ سفارش همیشه با `user=request.user` واکشی می‌شود (۴۰۴ برای دیگران)؛ داشبورد `staff_member_required`؛ API سفارش فقط `filter(user=…)` |
| **نشست و کوکی** | `HttpOnly`، `SameSite=Lax`؛ در تولید `Secure` برای نشست و CSRF؛ `logout` فقط با POST و نشست را می‌بندد |
| **دست‌کاری قیمت** | مرورگر هیچ قیمتی نمی‌فرستد؛ نشست فقط `id→تعداد` دارد؛ فیلد `expected_total` فقط برای **تشخیص** تغییر قیمت است و در صورت اختلاف سفارش رد می‌شود (تست `test_tampered_expected_total_is_rejected`، `test_browser_supplied_price_fields_are_ignored`) |
| **آپلود فایل** | پسوند مجاز (jpg/jpeg/png/webp)، سقف ۲ MB، اعتبارسنجی Pillow، تبدیل به WebP و حذف EXIF؛ SVG آپلود رد می‌شود (تست `test_disallowed_extension_and_oversize_are_rejected_by_validators`) |
| **اسرار** | `.env` در `.gitignore`؛ `.env.example` فقط جانگهدار؛ کلید API فقط در محیط؛ `pip-audit` و `check --deploy` اجرا شد |
| **Rate limiting** | ورود، ثبت‌نام، کوپن (۱۰/۵دقیقه)، نظر (۵/ساعت)، دستیار؛ شمارنده کش Django |
| **خطای امن** | `DEBUG=0` ← صفحهٔ خطای عمومی؛ پاسخ ۵۰۰ دستیار هیچ جزئیاتی نشت نمی‌دهد |
| **تشخیص تقلب پرداخت** | تأیید پرداخت فقط با امضای HMAC سمت سرور؛ `?status=success` یا امضای جعلی پرداخت را موفق نمی‌کند؛ یک پرداخت موفق برای هر سفارش (قید پایگاه داده)؛ کارت بانکی هیچ‌جا گرفته/ذخیره نمی‌شود |
| **لاگ** | بدون رمز/نشانی/متن گفتگو؛ لاگ ورود فقط IP و رویداد |
| **وابستگی‌ها** | `pip-audit -r requirements.txt` ← «No known vulnerabilities found» (2026-11-04) |

## ۳. تنظیمات تولید (هنگام `HELSIN_DEBUG=0`)
`SECURE_SSL_REDIRECT`، `SECURE_PROXY_SSL_HEADER`، `SESSION_COOKIE_SECURE`، `CSRF_COOKIE_SECURE`، HSTS یک‌ساله (+زیردامنه، preload)، `ALLOWED_HOSTS` و `CSRF_TRUSTED_ORIGINS` از محیط. `python manage.py check --deploy` → **0 issues**.

## ۴. آنچه هنوز باقی است (صادقانه)
* محدودکنندهٔ نرخ برای چندپردازه‌ای باید روی کش مشترک تنظیم شود.
* احراز هویت دومرحله‌ای، بازیابی رمز ایمیلی و تأیید ایمیل پیاده‌سازی نشده‌اند.
* درگاه واقعی و پیامک وجود ندارد؛ پرداخت Sandbox است و برای تولید باید با درگاه واقعی و تأیید سمت‌سرور (Verify API) جایگزین شود.
* CSP برای `/admin/` اعمال نمی‌شود (ویجت‌های درون‌خطی Django)؛ مدیریت با احراز هویت و CSRF محافظت می‌شود.
* تست نفوذ مستقل انجام نشده است؛ فقط آزمون‌های خودکار ذکرشده.
