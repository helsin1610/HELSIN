# مستند API نسخهٔ ۱ (`/api/v1/`)

ساخته‌شده با Django REST Framework. پاسخ‌ها JSON هستند؛ احراز هویت با **نشست (Session)** + CSRF است (همان نشست وب‌سایت). مبالغ **عدد صحیح تومان** هستند.

## قواعد عمومی
| موضوع | قرارداد |
|---|---|
| صفحه‌بندی | `?page=N`، اندازهٔ صفحه ۱۲؛ پاسخ `{count, next, previous, results}` |
| محدودیت نرخ (Throttle) | ناشناس ۱۲۰/دقیقه، کاربر ۲۴۰/دقیقه، دستیار ۲۰/دقیقه؛ خطای `429` |
| خطای اعتبارسنجی | `400` با `{field: [پیام…]}` |
| بدون ورود | `403` (احراز هویت Session) |
| متدهای نوشتن روی محصول/سفارش | `405` (کاتالوگ و سفارش فقط‌خواندنی‌اند) |

## نقاط پایانی
| متد | مسیر | دسترسی | شرح |
|---|---|---|---|
| GET | `/products/` | همه | فهرست محصولات فعال با فیلتر/جست‌وجو/مرتب‌سازی |
| GET | `/products/{slug}/` | همه | جزئیات + مشخصات + گالری |
| GET/POST | `/products/{slug}/reviews/` | GET همه (فقط تأییدشده‌ها) · POST کاربر وارد | فهرست / ثبت نظر (وضعیت اولیه: در انتظار تأیید) |
| GET | `/categories/` · `/brands/` | همه | فهرست (بدون صفحه‌بندی) |
| GET | `/favorites/` | کاربر وارد | محصولات علاقه‌مندی من |
| POST | `/favorites/` | کاربر وارد | بدنه `{product_id}` ← `201` (تکراری ساخته نمی‌شود) |
| DELETE | `/favorites/{product_id}/` | کاربر وارد | حذف |
| GET | `/orders/` · `/orders/{id}/` | کاربر وارد | **فقط سفارش‌های خودش** (سفارش دیگران `404`) |
| POST | `/agent/chat/` | همه (با Throttle) | بدنه `{message}` ← `{reply, products[], mode, notices[]}` — بدون حافظهٔ سمت سرور |

## پارامترهای فیلتر `GET /products/`
`q` (واژه‌ها؛ نرمال‌سازی فارسی)، `category` (slug)، `brand` (slug)، `min_price`، `max_price` (ارقام فارسی/لاتین)، `availability=in_stock`، `sort=newest|popular|price_low|price_high|name`. مقدار نامعتبر ← `400`.

## نمونه
```http
GET /api/v1/products/?q=سرم&max_price=800000&sort=price_low
```
```json
{
  "count": 1, "next": null, "previous": null,
  "results": [{
    "id": 1, "name": "سرم درخشان‌کننده گلو", "slug": "glow-serum", "sku": "HS-0001",
    "brand": "هلسین", "category": "مراقبت پوست",
    "price": 685000, "old_price": 790000, "in_stock": true, "stock": 10,
    "image": "/static/images/products/serum.svg", "url": "/products/glow-serum/",
    "is_sample_data": true, "rating": 4.5, "review_count": 2
  }]
}
```
```http
POST /api/v1/agent/chat/   {"message": "یک سرم زیر ۷۰۰ هزار تومان پیشنهاد بده"}
```

## داده‌ای که API عمداً نشان نمی‌دهد
نشانی، تلفن، کد پستی سفارش‌ها، شناسهٔ پرداخت، `search_text`، وضعیت داخلی غیرفعال بودن، نام کاربری دیگران جز نام نویسندهٔ نظر تأییدشده.

## آزمون‌ها
`api/tests/test_api.py` (۲۱ آزمون): مجوزها، صفحه‌بندی، فیلترها، `400` برای ورودی نامعتبر، فقط‌خواندنی بودن، جداسازی سفارش‌ها، علاقه‌مندی بدون تکرار، نظر با پاک‌سازی HTML، Throttle دستیار.
