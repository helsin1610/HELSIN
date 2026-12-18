-- HELSIN: پرس‌وجوهای نمونهٔ درس پایگاه داده روی PostgreSQL (نام جدول‌ها = طرح نهایی؛ docs/DATABASE.md)
-- هر پرس‌وجو در PostgreSQL 17 اجرا و راستی‌آزمایی شده است (خروجی: docs/submission/queries_result.txt)

-- 1) محصولات فعال همراه دسته و برند (JOIN)
SELECT p.sku, p.name, c.name AS category, b.name AS brand, p.price, p.stock
FROM products_product p
JOIN products_category c ON c.id = p.category_id
LEFT JOIN products_brand b ON b.id = p.brand_id
WHERE p.is_available
ORDER BY p.price;

-- 2) میانگین، کمینه و بیشینهٔ قیمت هر دسته (GROUP BY + HAVING)
SELECT c.name, COUNT(*) AS products, ROUND(AVG(p.price)) AS avg_price, MIN(p.price) AS min_price, MAX(p.price) AS max_price
FROM products_category c JOIN products_product p ON p.category_id = c.id
GROUP BY c.id, c.name
HAVING COUNT(*) >= 1
ORDER BY avg_price DESC;

-- 3) فروش (سفارش‌های غیر لغوشده) به تفکیک وضعیت پرداخت
SELECT payment_status, COUNT(*) AS orders, SUM(total_price) AS total
FROM products_order WHERE status <> 'cancelled'
GROUP BY payment_status ORDER BY total DESC;

-- 4) پرفروش‌ترین محصولات (جمع تعداد و درآمد از اقلام سفارش‌های غیر لغوشده)
SELECT oi.product_name, SUM(oi.quantity) AS units, SUM(oi.unit_price * oi.quantity) AS revenue
FROM products_orderitem oi JOIN products_order o ON o.id = oi.order_id
WHERE o.status <> 'cancelled'
GROUP BY oi.product_id, oi.product_name
ORDER BY units DESC, revenue DESC;

-- 5) سفارش‌های هر کاربر با مبلغ تجمعی (Window function)
SELECT u.username, o.order_number, o.created_at::date AS day, o.total_price,
       SUM(o.total_price) OVER (PARTITION BY u.id ORDER BY o.created_at) AS running_total
FROM products_order o JOIN auth_user u ON u.id = o.user_id
WHERE o.status <> 'cancelled'
ORDER BY u.username, o.created_at;

-- 6) سازگاری مبلغ سفارش با جمع اقلام (باید صفر ردیف برگرداند)
SELECT o.order_number, o.subtotal, SUM(oi.unit_price * oi.quantity) AS items_total
FROM products_order o JOIN products_orderitem oi ON oi.order_id = o.id
GROUP BY o.id HAVING o.subtotal <> SUM(oi.unit_price * oi.quantity);

-- 7) تطبیق دفتر گردش موجودی با موجودی فعلی (باید صفر ردیف برگرداند برای محصولاتی که از ابتدا ثبت شده‌اند)
SELECT p.sku, p.stock, m.last_after
FROM products_product p
JOIN LATERAL (SELECT stock_after AS last_after FROM products_inventorymovement
              WHERE product_id = p.id ORDER BY created_at DESC, id DESC LIMIT 1) m ON TRUE
WHERE p.stock <> m.last_after;

-- 8) محصولات کم‌موجودی و ناموجود
SELECT sku, name, stock,
       CASE WHEN stock = 0 THEN 'ناموجود' WHEN stock <= 5 THEN 'کم' ELSE 'عادی' END AS level
FROM products_product WHERE is_available AND stock <= 5 ORDER BY stock, name;

-- 9) میانگین امتیاز و تعداد نظرهای تأییدشدهٔ هر محصول (LEFT JOIN)
SELECT p.name, COUNT(r.id) AS approved_reviews, ROUND(AVG(r.rating), 2) AS avg_rating
FROM products_product p
LEFT JOIN engagement_review r ON r.product_id = p.id AND r.status = 'approved'
GROUP BY p.id, p.name ORDER BY avg_rating DESC NULLS LAST;

-- 10) مصرف کوپن‌ها (فعال، آزادنشده)
SELECT c.code, c.usage_limit, c.times_used, COUNT(r.id) FILTER (WHERE r.released_at IS NULL) AS active_redemptions,
       COALESCE(SUM(r.amount) FILTER (WHERE r.released_at IS NULL), 0) AS total_discount
FROM products_coupon c LEFT JOIN products_couponredemption r ON r.coupon_id = c.id
GROUP BY c.id ORDER BY c.code;

-- 11) فروش روزانه (۳۰ روز اخیر)
SELECT created_at::date AS day, COUNT(*) AS orders, SUM(total_price) AS sales
FROM products_order
WHERE status <> 'cancelled' AND created_at >= now() - interval '30 days'
GROUP BY 1 ORDER BY 1;

-- 12) سفارش‌هایی که هیچ پرداخت موفقی ندارند (Anti-join)
SELECT o.order_number, o.status, o.total_price
FROM products_order o
WHERE o.status <> 'cancelled'
  AND NOT EXISTS (SELECT 1 FROM products_payment p WHERE p.order_id = o.id AND p.status = 'succeeded');

-- 13) جست‌وجوی متنی روی ستون نرمال‌شده (ی/ک/ارقام یکسان شده‌اند)
SELECT name, price FROM products_product WHERE is_available AND search_text LIKE '%سرم%' ORDER BY price;

-- 14) نمایش قیود CHECK مدل سفارش (کاتالوگ سیستم)
SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
WHERE conrelid = 'products_order'::regclass AND contype = 'c' ORDER BY conname;
