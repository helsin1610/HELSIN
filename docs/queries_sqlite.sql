-- HELSIN: نمونه پرس‌وجوهای آموزشی برای SQLite (پس از اجرای migrate)
-- 1) نمایش محصولات همراه نام دسته
SELECT p.name, c.name AS category, p.price, p.is_available FROM products_product p JOIN products_category c ON c.id=p.category_id;
-- 2) مرتب‌سازی ارزان‌ترین محصولات
SELECT name, price FROM products_product WHERE is_available=1 ORDER BY price ASC;
-- 3) میانگین قیمت هر دسته (GROUP BY)
SELECT c.name, ROUND(AVG(p.price),0) AS avg_price FROM products_category c JOIN products_product p ON p.category_id=c.id GROUP BY c.id,c.name;
-- 4) تعداد محصولات هر دسته
SELECT c.name, COUNT(p.id) AS product_count FROM products_category c LEFT JOIN products_product p ON p.category_id=c.id GROUP BY c.id,c.name;
-- 5) گزارش مبلغ سفارش‌ها بر اساس وضعیت
SELECT status, COUNT(*) AS orders_count, SUM(total_price) AS sales_total FROM products_order GROUP BY status;
-- 6) سفارش‌های هر کاربر (auth_user)
SELECT u.username, o.id, o.created_at, o.total_price, o.status FROM products_order o JOIN auth_user u ON u.id=o.user_id ORDER BY o.created_at DESC;
-- 7) جزئیات اقلام سفارش
SELECT oi.order_id, oi.product_name, oi.quantity, oi.unit_price, oi.quantity*oi.unit_price AS line_total FROM products_orderitem oi ORDER BY oi.order_id;
-- 8) جست‌وجوی محصولات در بازه قیمت نمونه
SELECT name, price FROM products_product WHERE price BETWEEN 300000 AND 600000 AND is_available=1;
