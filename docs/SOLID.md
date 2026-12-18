# اصول SOLID در کد واقعی HELSIN

هر مثال از کد نهایی پروژه است (مسیر فایل ذکر شده). این‌ها ادعا نیستند؛ با خواندن همان فایل قابل بررسی‌اند.

## S — Single Responsibility (مسئولیت واحد)
**پیش از تغییر:** تمام منطق ثبت سفارش، محاسبهٔ قیمت و کسر موجودی داخل یک تابع بلند `checkout()` در `views.py` بود.

**پس از تغییر:** هر کلاس یک دلیل برای تغییر دارد:

| کلاس | تنها مسئولیت | فایل |
|---|---|---|
| `PricingService` | محاسبهٔ مبلغ | `products/services/pricing.py` |
| `CouponService` | اعتبارسنجی/مصرف کوپن | `products/services/coupons.py` |
| `InventoryService` | قفل و تغییر موجودی + دفتر گردش | `products/services/inventory.py` |
| `OrderService` | هماهنگی ثبت/لغو سفارش در تراکنش | `products/services/orders.py` |
| `PaymentService` | چرخهٔ پرداخت | `products/services/payments.py` |
| `checkout` (view) | فقط HTTP: فرم → سرویس → ریدایرکت | `products/views.py` |

همچنین در ماژول دستیار: `security.py` (امنیت)، `nlu.py` (فهم متن در حالت نمایشی)، `orchestrator.py` (حلقهٔ ابزار)، `conversation.py` (حافظه)، `cards.py` (کارت محصول).

## O — Open/Closed (باز برای توسعه، بسته برای تغییر)
* **روش ارسال جدید** بدون تغییر `PricingService`/`OrderService`: کافی است یک شیء با `code/title/quote()` ثبت شود.
  ```python
  # products/tests/test_pricing.py :: test_registry_is_open_for_extension
  registry = default_registry()
  registry.register(FlatRateShipping('pickup', 'Pickup', Decimal(0)))
  ```
* **استراتژی تخفیف جدید**: `compute_discount(coupon, subtotal, strategies)` با دیکشنری `DISCOUNT_STRATEGIES` کار می‌کند (`PercentageDiscount`، `FixedAmountDiscount`). افزودن «تخفیف پله‌ای» = یک کلاس جدید + یک مقدار در `Coupon.TYPE_CHOICES`.
* **ارائه‌دهندهٔ هوش مصنوعی جدید**: یک کلاس `LLMProvider` + یک شرط در `agent/providers/__init__.py`.
* **ابزار جدید دستیار**: یک زیرکلاس `Tool` + ثبت در `agent/tools/registry.py::default_registry`.

## L — Liskov Substitution (جایگزینی لیسکوف)
هر پیاده‌سازی باید جای انتزاع بنشیند بدون اینکه قرارداد را بشکند:
* `LocalDemoProvider` و `AnthropicProvider` هر دو `next_step(request) -> ProviderStep` را با همان معنا برمی‌گردانند؛ `AgentOrchestrator` بین آن‌ها فرقی نمی‌گذارد و در خطا به محلی برمی‌گردد (تست `test_provider_failure_falls_back_to_local_with_notice`).
* `FlatRateShipping` هر `ShippingMethod` دیگر را بدون تغییر در `PricingService` جایگزین می‌کند (تست `test_new_strategy_can_be_injected` برای تخفیف‌ها).
* ابزارها: همهٔ زیرکلاس‌های `Tool` فقط‌خواندنی‌اند؛ `ToolRegistry.__init__` اگر ابزاری `read_only=False` باشد **رد می‌کند** تا هیچ زیرکلاسی قرارداد «فقط خواندنی» را نشکند (تست `test_registry_refuses_to_register_a_write_tool`).

## I — Interface Segregation (جداسازی رابط)
رابط‌ها کوچک و متمرکزند (Python `Protocol`):

| رابط | متدها | چه کسی فقط همین را می‌بیند |
|---|---|---|
| `ShippingMethod` | `quote()` | `PricingService` |
| `DiscountStrategy` | `amount()` | `compute_discount` |
| `RefundHandler` | `refund_order()` | `OrderService` (نه کل `PaymentService`) |
| `PaymentProvider` | `gateway_url/verify/refund` | `PaymentService` |
| `Tool` | `run()` + اسکیما | `ToolRegistry` |

`OrderService` از پرداخت فقط «بازپرداخت» را می‌داند؛ نه شروع پرداخت و نه امضا را.

## D — Dependency Inversion (وارونگی وابستگی)
منطق اصلی به زیرساخت مشخص وابسته نیست:
```python
# products/services/orders.py
class OrderService:
    def __init__(self, pricing=None, inventory=None, coupons=None, numbers=None,
                 refunds: RefundHandler | None = None, clock=timezone.now): ...
```
* `OrderService` به `RefundHandler` (انتزاع) وابسته است، نه به `PaymentService`/درگاه. اتصال واقعی فقط در `build_order_service()` رخ می‌دهد.
* `clock` تزریق می‌شود تا تست‌ها زمان را کنترل کنند.
* `AgentOrchestrator(provider, registry, config, fallback)` به `LLMProvider` انتزاعی وابسته است؛ در تست‌ها ارائه‌دهندهٔ ساختگی (Mock/Recorder/Hijacked) تزریق می‌شود.
* `AnthropicProvider(transport=...)` انتقال HTTP را تزریق می‌گیرد؛ همین باعث شد بتوان آن را بدون شبکه و بدون کلید تست کرد.

## چیزهایی که عمداً ساده ماندند
Repository برای هر مدل ساخته نشد: ORM جنگو خودش لایهٔ دسترسی است و فقط جایی که سودی داشت (کوئری‌های خواندنی پیچیده) *selector* اضافه شد.
