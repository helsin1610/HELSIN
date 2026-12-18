# طراحی پایگاه داده HELSIN (PostgreSQL 17)

این سند **به‌صورت خودکار از کاتالوگ زندهٔ PostgreSQL تولید شده است** (`scripts/gen_docs_assets.py`) و بنابراین با پایگاه داده‌ای که برنامه واقعاً استفاده می‌کند هم‌خوان است. قراردادهای کلی: همهٔ مبالغ به **تومان** و به‌صورت `numeric(14,0)` (عدد صحیح دقیق) ذخیره می‌شوند؛ زمان‌ها `timestamptz` هستند.

![ERD](diagrams/erd_full.png)

نمودار فشرده: `diagrams/erd_compact.png` — متن Mermaid: `diagrams/erd.mmd`

## `auth_user`

کاربران (مدل داخلی Django) — مشتری و کارمند فروشگاه

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `integer` | خیر | — | PK |
| `password` | `varchar(128)` | خیر | — |  |
| `last_login` | `timestamptz` | بله | — |  |
| `is_superuser` | `boolean` | خیر | — |  |
| `username` | `varchar(150)` | خیر | — | UNIQUE |
| `first_name` | `varchar(150)` | خیر | — |  |
| `last_name` | `varchar(150)` | خیر | — |  |
| `email` | `varchar(254)` | خیر | — |  |
| `is_staff` | `boolean` | خیر | — |  |
| `is_active` | `boolean` | خیر | — |  |
| `date_joined` | `timestamptz` | خیر | — |  |

**قیدها (CHECK / UNIQUE):**

- `auth_user_username_key` — `UNIQUE (username)`

**ایندکس‌ها:**

- `auth_user_pkey` (UNIQUE)
- `auth_user_username_6821ab7c_like`
- `auth_user_username_key` (UNIQUE)

## `products_category`

دسته‌بندی محصولات

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `name` | `varchar(100)` | خیر | — |  |
| `slug` | `varchar(50)` | خیر | — | UNIQUE |

**قیدها (CHECK / UNIQUE):**

- `products_category_slug_key` — `UNIQUE (slug)`

**ایندکس‌ها:**

- `products_category_pkey` (UNIQUE)
- `products_category_slug_c558efae_like`
- `products_category_slug_key` (UNIQUE)

## `products_brand`

برندها (فقط برندهای راستی‌آزمایی‌شده + برند نمونهٔ هلسین)

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `name` | `varchar(100)` | خیر | — | UNIQUE |
| `name_en` | `varchar(100)` | خیر | — |  |
| `slug` | `varchar(50)` | خیر | — | UNIQUE |
| `country` | `varchar(60)` | خیر | — |  |
| `description` | `text` | خیر | — |  |
| `website` | `varchar(200)` | خیر | — |  |
| `logo` | `varchar(100)` | بله | — |  |
| `data_source` | `varchar(300)` | خیر | — |  |
| `is_active` | `boolean` | خیر | — |  |

**قیدها (CHECK / UNIQUE):**

- `products_brand_name_key` — `UNIQUE (name)`
- `products_brand_slug_key` — `UNIQUE (slug)`

**ایندکس‌ها:**

- `products_brand_name_8e67b7a6_like`
- `products_brand_name_key` (UNIQUE)
- `products_brand_pkey` (UNIQUE)
- `products_brand_slug_925fd11b_like`
- `products_brand_slug_key` (UNIQUE)

## `products_product`

محصولات (قیمت به تومان، موجودی، مشخصات JSON، نمایهٔ جست‌وجوی نرمال‌شده)

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `name` | `varchar(180)` | خیر | — |  |
| `slug` | `varchar(50)` | خیر | — | UNIQUE |
| `description` | `text` | خیر | — |  |
| `price` | `numeric(14,0)` | خیر | — |  |
| `old_price` | `numeric(14,0)` | بله | — |  |
| `image` | `varchar(100)` | بله | — |  |
| `image_url` | `varchar(500)` | خیر | — |  |
| `is_featured` | `boolean` | خیر | — |  |
| `is_new` | `boolean` | خیر | — |  |
| `is_available` | `boolean` | خیر | — |  |
| `created_at` | `timestamptz` | خیر | — |  |
| `category_id` | `bigint` | خیر | — | FK → `products_category.id` |
| `stock` | `integer` | خیر | — |  |
| `image_alt` | `varchar(200)` | خیر | — |  |
| `is_sample_data` | `boolean` | خیر | — |  |
| `manufacturer` | `varchar(150)` | خیر | — |  |
| `search_text` | `text` | خیر | — |  |
| `sku` | `varchar(40)` | بله | — | UNIQUE |
| `specifications` | `jsonb` | خیر | — |  |
| `updated_at` | `timestamptz` | خیر | — |  |
| `brand_id` | `bigint` | بله | — | FK → `products_brand.id` |

**قیدها (CHECK / UNIQUE):**

- `product_old_price_above_price` — `CHECK (((old_price IS NULL) OR (old_price > price)))`
- `product_price_positive` — `CHECK ((price > (0)::numeric))`
- `products_product_stock_check` — `CHECK ((stock >= 0))`
- `products_product_sku_key` — `UNIQUE (sku)`
- `products_product_slug_key` — `UNIQUE (slug)`

**ایندکس‌ها:**

- `product_active_category_idx`
- `product_active_price_idx`
- `product_created_idx`
- `products_product_brand_id_3e2e8fd1`
- `products_product_category_id_9b594869`
- `products_product_pkey` (UNIQUE)
- `products_product_sku_3c51a516_like`
- `products_product_sku_key` (UNIQUE)
- `products_product_slug_70d3148d_like`
- `products_product_slug_key` (UNIQUE)

## `products_product_related_products`

جدول واسط رابطهٔ چندبه‌چند «محصولات مرتبط»

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `from_product_id` | `bigint` | خیر | — | FK → `products_product.id` |
| `to_product_id` | `bigint` | خیر | — | FK → `products_product.id` |

**قیدها (CHECK / UNIQUE):**

- `products_product_related_from_product_id_to_produ_573068b7_uniq` — `UNIQUE (from_product_id, to_product_id)`

**ایندکس‌ها:**

- `products_product_related_from_product_id_to_produ_573068b7_uniq` (UNIQUE)
- `products_product_related_products_from_product_id_8389e691`
- `products_product_related_products_pkey` (UNIQUE)
- `products_product_related_products_to_product_id_0d523260`

## `products_productimage`

گالری تصاویر محصول

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `image` | `varchar(100)` | خیر | — |  |
| `alt_text` | `varchar(200)` | خیر | — |  |
| `sort_order` | `smallint` | خیر | — |  |
| `product_id` | `bigint` | خیر | — | FK → `products_product.id` |

**قیدها (CHECK / UNIQUE):**

- `products_productimage_sort_order_check` — `CHECK ((sort_order >= 0))`

**ایندکس‌ها:**

- `products_productimage_pkey` (UNIQUE)
- `products_productimage_product_id_e747596a`

## `products_coupon`

کوپن‌های تخفیف

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `code` | `varchar(40)` | خیر | — | UNIQUE |
| `description` | `varchar(200)` | خیر | — |  |
| `discount_type` | `varchar(10)` | خیر | — |  |
| `value` | `numeric(14,0)` | خیر | — |  |
| `min_order_amount` | `numeric(14,0)` | خیر | — |  |
| `max_discount_amount` | `numeric(14,0)` | بله | — |  |
| `usage_limit` | `integer` | بله | — |  |
| `per_user_limit` | `integer` | خیر | — |  |
| `times_used` | `integer` | خیر | — |  |
| `starts_at` | `timestamptz` | بله | — |  |
| `expires_at` | `timestamptz` | بله | — |  |
| `is_active` | `boolean` | خیر | — |  |
| `created_at` | `timestamptz` | خیر | — |  |

**قیدها (CHECK / UNIQUE):**

- `coupon_percent_at_most_100` — `CHECK ((((discount_type)::text = 'fixed'::text) OR (value <= (100)::numeric)))`
- `coupon_usage_within_limit` — `CHECK (((usage_limit IS NULL) OR (times_used <= usage_limit)))`
- `coupon_valid_period` — `CHECK (((expires_at IS NULL) OR (starts_at IS NULL) OR (expires_at > starts_at)))`
- `coupon_value_positive` — `CHECK ((value > (0)::numeric))`
- `products_coupon_per_user_limit_check` — `CHECK ((per_user_limit >= 0))`
- `products_coupon_times_used_check` — `CHECK ((times_used >= 0))`
- `products_coupon_usage_limit_check` — `CHECK ((usage_limit >= 0))`
- `products_coupon_code_key` — `UNIQUE (code)`

**ایندکس‌ها:**

- `products_coupon_code_4fa2b494_like`
- `products_coupon_code_key` (UNIQUE)
- `products_coupon_pkey` (UNIQUE)

## `products_couponredemption`

ثبت هر بار استفاده از کوپن (برای محدودیت‌ها و بازگشت هنگام لغو)

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `amount` | `numeric(14,0)` | خیر | — |  |
| `created_at` | `timestamptz` | خیر | — |  |
| `released_at` | `timestamptz` | بله | — |  |
| `coupon_id` | `bigint` | خیر | — | FK → `products_coupon.id` |
| `order_id` | `bigint` | خیر | — | FK → `products_order.id` |
| `user_id` | `integer` | خیر | — | FK → `auth_user.id` |

**قیدها (CHECK / UNIQUE):**

- `products_couponredemption_order_id_key` — `UNIQUE (order_id)`

**ایندکس‌ها:**

- `products_couponredemption_coupon_id_447ce3f3`
- `products_couponredemption_order_id_key` (UNIQUE)
- `products_couponredemption_pkey` (UNIQUE)
- `products_couponredemption_user_id_965c27c7`
- `redemption_coupon_user_idx`

## `products_order`

سفارش‌ها (مبالغ، وضعیت سفارش و وضعیت پرداخت جدا از هم)

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `full_name` | `varchar(150)` | خیر | — |  |
| `phone` | `varchar(20)` | خیر | — |  |
| `address` | `text` | خیر | — |  |
| `postal_code` | `varchar(20)` | خیر | — |  |
| `status` | `varchar(20)` | خیر | — |  |
| `total_price` | `numeric(14,0)` | خیر | — |  |
| `created_at` | `timestamptz` | خیر | — |  |
| `user_id` | `integer` | خیر | — | FK → `auth_user.id` |
| `cancelled_at` | `timestamptz` | بله | — |  |
| `city` | `varchar(60)` | خیر | — |  |
| `coupon_code` | `varchar(40)` | خیر | — |  |
| `discount_total` | `numeric(14,0)` | خیر | — |  |
| `idempotency_key` | `varchar(64)` | بله | — |  |
| `order_number` | `varchar(24)` | بله | — | UNIQUE |
| `payment_status` | `varchar(20)` | خیر | — |  |
| `province` | `varchar(60)` | خیر | — |  |
| `shipping_fee` | `numeric(14,0)` | خیر | — |  |
| `shipping_method` | `varchar(30)` | خیر | — |  |
| `subtotal` | `numeric(14,0)` | خیر | — |  |
| `updated_at` | `timestamptz` | خیر | — |  |
| `coupon_id` | `bigint` | بله | — | FK → `products_coupon.id` |

**قیدها (CHECK / UNIQUE):**

- `order_amounts_non_negative` — `CHECK (((discount_total >= (0)::numeric) AND (shipping_fee >= (0)::numeric) AND (subtotal >= (0)::numeric) AND (total_price >= (0)::numeric)))`
- `order_discount_within_subtotal` — `CHECK ((discount_total <= subtotal))`
- `order_total_is_consistent` — `CHECK ((total_price = ((subtotal - discount_total) + shipping_fee)))`
- `products_order_order_number_key` — `UNIQUE (order_number)`

**ایندکس‌ها:**

- `order_payment_status_idx`
- `order_status_created_idx`
- `order_unique_idempotency_per_user` (UNIQUE)
- `order_user_created_idx`
- `products_order_coupon_id_c2ee11d3`
- `products_order_order_number_35b17667_like`
- `products_order_order_number_key` (UNIQUE)
- `products_order_pkey` (UNIQUE)
- `products_order_user_id_dfb540d8`

## `products_orderitem`

اقلام سفارش با تصویر لحظه‌ای نام/قیمت

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `product_name` | `varchar(180)` | خیر | — |  |
| `unit_price` | `numeric(14,0)` | خیر | — |  |
| `quantity` | `integer` | خیر | — |  |
| `order_id` | `bigint` | خیر | — | FK → `products_order.id` |
| `product_id` | `bigint` | خیر | — | FK → `products_product.id` |
| `sku` | `varchar(40)` | خیر | — |  |

**قیدها (CHECK / UNIQUE):**

- `orderitem_quantity_positive` — `CHECK ((quantity >= 1))`
- `orderitem_unit_price_non_negative` — `CHECK ((unit_price >= (0)::numeric))`
- `products_orderitem_quantity_check` — `CHECK ((quantity >= 0))`
- `orderitem_unique_product_per_order` — `UNIQUE (order_id, product_id)`

**ایندکس‌ها:**

- `orderitem_unique_product_per_order` (UNIQUE)
- `products_orderitem_order_id_09ecb3c7`
- `products_orderitem_pkey` (UNIQUE)
- `products_orderitem_product_id_60e2b174`

## `products_orderstatushistory`

تاریخچهٔ تغییر وضعیت سفارش

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `from_status` | `varchar(20)` | خیر | — |  |
| `to_status` | `varchar(20)` | خیر | — |  |
| `note` | `varchar(200)` | خیر | — |  |
| `created_at` | `timestamptz` | خیر | — |  |
| `changed_by_id` | `integer` | بله | — | FK → `auth_user.id` |
| `order_id` | `bigint` | خیر | — | FK → `products_order.id` |

**ایندکس‌ها:**

- `products_orderstatushistory_changed_by_id_21ab9a67`
- `products_orderstatushistory_order_id_437719c5`
- `products_orderstatushistory_pkey` (UNIQUE)

## `products_payment`

تراکنش‌های پرداخت (فعلاً فقط Sandbox)

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `public_id` | `uuid` | خیر | — | UNIQUE |
| `provider` | `varchar(30)` | خیر | — |  |
| `amount` | `numeric(14,0)` | خیر | — |  |
| `status` | `varchar(12)` | خیر | — |  |
| `reference` | `varchar(64)` | خیر | — |  |
| `failure_reason` | `varchar(200)` | خیر | — |  |
| `is_sandbox` | `boolean` | خیر | — |  |
| `created_at` | `timestamptz` | خیر | — |  |
| `updated_at` | `timestamptz` | خیر | — |  |
| `verified_at` | `timestamptz` | بله | — |  |
| `order_id` | `bigint` | خیر | — | FK → `products_order.id` |

**قیدها (CHECK / UNIQUE):**

- `payment_amount_positive` — `CHECK ((amount > (0)::numeric))`
- `products_payment_public_id_key` — `UNIQUE (public_id)`

**ایندکس‌ها:**

- `payment_one_success_per_order` (UNIQUE)
- `payment_unique_provider_reference` (UNIQUE)
- `products_payment_order_id_13c5552c`
- `products_payment_pkey` (UNIQUE)
- `products_payment_public_id_key` (UNIQUE)

## `products_inventorymovement`

دفتر گردش موجودی

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `change` | `integer` | خیر | — |  |
| `stock_after` | `integer` | خیر | — |  |
| `reason` | `varchar(20)` | خیر | — |  |
| `note` | `varchar(200)` | خیر | — |  |
| `created_at` | `timestamptz` | خیر | — |  |
| `actor_id` | `integer` | بله | — | FK → `auth_user.id` |
| `order_id` | `bigint` | بله | — | FK → `products_order.id` |
| `product_id` | `bigint` | خیر | — | FK → `products_product.id` |

**قیدها (CHECK / UNIQUE):**

- `movement_change_non_zero` — `CHECK ((NOT (change = 0)))`
- `products_inventorymovement_stock_after_check` — `CHECK ((stock_after >= 0))`

**ایندکس‌ها:**

- `movement_product_created_idx`
- `products_inventorymovement_actor_id_7bf8e117`
- `products_inventorymovement_order_id_c95985fa`
- `products_inventorymovement_pkey` (UNIQUE)
- `products_inventorymovement_product_id_66373dd8`

## `engagement_favorite`

علاقه‌مندی‌های کاربران

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `created_at` | `timestamptz` | خیر | — |  |
| `product_id` | `bigint` | خیر | — | FK → `products_product.id` |
| `user_id` | `integer` | خیر | — | FK → `auth_user.id` |

**قیدها (CHECK / UNIQUE):**

- `favorite_unique_user_product` — `UNIQUE (user_id, product_id)`

**ایندکس‌ها:**

- `engagement_favorite_pkey` (UNIQUE)
- `engagement_favorite_product_id_615c693e`
- `engagement_favorite_user_id_f78c52c4`
- `favorite_unique_user_product` (UNIQUE)

## `engagement_review`

نظرها و امتیازها (با تأیید مدیر)

| ستون | نوع | Null | پیش‌فرض | کلید |
|---|---|---|---|---|
| `id` | `bigint` | خیر | — | PK |
| `rating` | `smallint` | خیر | — |  |
| `title` | `varchar(100)` | خیر | — |  |
| `body` | `text` | خیر | — |  |
| `status` | `varchar(10)` | خیر | — |  |
| `is_verified_purchase` | `boolean` | خیر | — |  |
| `created_at` | `timestamptz` | خیر | — |  |
| `moderated_at` | `timestamptz` | بله | — |  |
| `moderated_by_id` | `integer` | بله | — | FK → `auth_user.id` |
| `product_id` | `bigint` | خیر | — | FK → `products_product.id` |
| `user_id` | `integer` | خیر | — | FK → `auth_user.id` |

**قیدها (CHECK / UNIQUE):**

- `engagement_review_rating_check` — `CHECK ((rating >= 0))`
- `review_rating_between_1_and_5` — `CHECK (((rating >= 1) AND (rating <= 5)))`
- `review_unique_user_product` — `UNIQUE (product_id, user_id)`

**ایندکس‌ها:**

- `engagement_review_moderated_by_id_902adaa6`
- `engagement_review_pkey` (UNIQUE)
- `engagement_review_product_id_c6425d32`
- `engagement_review_user_id_95dcd29a`
- `review_product_status_idx`
- `review_unique_user_product` (UNIQUE)

---
**جمع:** 15 جدول، 74 قید (شامل کلیدهای اصلی و خارجی)، 71 ایندکس.
