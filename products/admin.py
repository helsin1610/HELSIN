from django import forms
from django.contrib import admin, messages

from .models import (Brand, Category, Coupon, CouponRedemption, InventoryMovement, Order, OrderItem,
                     OrderStatusHistory, Payment, Product, ProductImage)
from .services import build_order_service
from .services.errors import StoreError
from .services.inventory import InventoryService

admin.site.site_header = 'مدیریت فروشگاه هلسین'
admin.site.site_title = 'HELSIN Admin'
admin.site.index_title = 'مدیریت کاتالوگ، سفارش‌ها و انبار'


class SpecificationsField(forms.CharField):
    """Edit the JSON specifications as plain lines ``ویژگی: مقدار`` (one per line)."""
    widget = forms.Textarea(attrs={'rows': 6, 'dir': 'rtl'})

    def prepare_value(self, value):
        if isinstance(value, dict):
            return '\n'.join(f'{k}: {v}' for k, v in value.items())
        return value

    def to_python(self, value):
        value = super().to_python(value)
        specs = {}
        for line in (value or '').splitlines():
            line = line.strip()
            if not line:
                continue
            key, sep, val = line.replace('：', ':').partition(':')
            if not sep or not key.strip() or not val.strip():
                raise forms.ValidationError(f'هر خط باید به شکل «ویژگی: مقدار» باشد: {line[:40]}')
            specs[key.strip()[:60]] = val.strip()[:150]
        if len(specs) > 30:
            raise forms.ValidationError('حداکثر ۳۰ ویژگی مجاز است.')
        return specs


class ProductAdminForm(forms.ModelForm):
    specifications = SpecificationsField(required=False, label='مشخصات', help_text='هر خط: «ویژگی: مقدار»')

    class Meta:
        model = Product
        fields = '__all__'

    def clean(self):
        data = super().clean()
        price, old_price = data.get('price'), data.get('old_price')
        if price is not None and old_price is not None and old_price <= price:
            self.add_error('old_price', 'قیمت قبلی باید بیشتر از قیمت فعلی باشد (یا خالی بماند).')
        return data


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ('name', 'name_en', 'country', 'is_active')
    list_filter = ('is_active', 'country')
    search_fields = ('name', 'name_en')
    prepopulated_fields = {'slug': ('name_en',)}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductAdminForm
    list_display = ('name', 'sku', 'brand', 'category', 'price', 'stock', 'is_available', 'is_featured', 'is_new', 'is_sample_data')
    list_editable = ('stock', 'is_available')
    list_filter = ('is_available', 'category', 'brand', 'is_featured', 'is_new', 'is_sample_data')
    list_select_related = ('category', 'brand')
    search_fields = ('name', 'sku', 'description')
    prepopulated_fields = {'slug': ('name',)}
    filter_horizontal = ('related_products',)
    inlines = [ProductImageInline]
    actions = ['activate_products', 'deactivate_products']
    readonly_fields = ('created_at', 'updated_at')

    def save_model(self, request, obj, form, change):
        """Stock edits are routed through InventoryService so every change lands in the movement ledger."""
        new_stock = obj.stock
        if change:
            obj.stock = Product.objects.values_list('stock', flat=True).get(pk=obj.pk)
        else:
            obj.stock = 0
        super().save_model(request, obj, form, change)
        if new_stock != obj.stock:
            InventoryService().adjust(obj.pk, new_stock, request.user, 'ثبت از پنل مدیریت')

    @admin.action(description='فعال کردن محصولات انتخاب‌شده')
    def activate_products(self, request, queryset):
        self.message_user(request, f'{queryset.update(is_available=True)} محصول فعال شد.', messages.SUCCESS)

    @admin.action(description='غیرفعال کردن محصولات انتخاب‌شده')
    def deactivate_products(self, request, queryset):
        self.message_user(request, f'{queryset.update(is_available=False)} محصول غیرفعال شد.', messages.WARNING)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    readonly_fields = ('product', 'product_name', 'sku', 'unit_price', 'quantity')

    def has_add_permission(self, request, obj=None):
        return False


class StatusHistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 0
    can_delete = False
    readonly_fields = ('from_status', 'to_status', 'changed_by', 'note', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'full_name', 'user', 'subtotal', 'discount_total', 'shipping_fee', 'total_price',
                    'status', 'payment_status', 'created_at')
    list_filter = ('status', 'payment_status', 'created_at')
    list_select_related = ('user',)
    search_fields = ('order_number', 'full_name', 'phone', 'user__username')
    date_hierarchy = 'created_at'
    inlines = [OrderItemInline, StatusHistoryInline]
    fields = ('order_number', 'user', 'full_name', 'phone', 'province', 'city', 'address', 'postal_code',
              'status', 'payment_status', 'shipping_method', 'coupon_code', 'subtotal', 'discount_total',
              'shipping_fee', 'total_price', 'created_at', 'cancelled_at')
    # Status can only change through the actions below (validated transitions); everything else is a historical record.
    readonly_fields = fields
    actions = ['mark_processing', 'mark_sent', 'mark_completed', 'cancel_orders']

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def _apply(self, request, queryset, new_status):
        service, ok = build_order_service(), 0
        for order in queryset:
            try:
                service.change_status(order.pk, new_status, request.user, 'تغییر از پنل مدیریت')
                ok += 1
            except StoreError as error:
                self.message_user(request, f'{order.reference}: {error}', messages.ERROR)
        if ok:
            self.message_user(request, f'وضعیت {ok} سفارش به‌روزرسانی شد.', messages.SUCCESS)

    @admin.action(description='تغییر وضعیت به «در حال آماده‌سازی»')
    def mark_processing(self, request, queryset):
        self._apply(request, queryset, 'processing')

    @admin.action(description='تغییر وضعیت به «ارسال‌شده»')
    def mark_sent(self, request, queryset):
        self._apply(request, queryset, 'sent')

    @admin.action(description='تغییر وضعیت به «تکمیل‌شده»')
    def mark_completed(self, request, queryset):
        self._apply(request, queryset, 'completed')

    @admin.action(description='لغو سفارش (بازگرداندن موجودی، آزادسازی کوپن و بازپرداخت)')
    def cancel_orders(self, request, queryset):
        self._apply(request, queryset, 'cancelled')


class RedemptionInline(admin.TabularInline):
    model = CouponRedemption
    extra = 0
    can_delete = False
    readonly_fields = ('user', 'order', 'amount', 'created_at', 'released_at')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_type', 'value', 'min_order_amount', 'max_discount_amount', 'usage_limit',
                    'times_used', 'per_user_limit', 'starts_at', 'expires_at', 'is_active')
    list_filter = ('is_active', 'discount_type')
    search_fields = ('code', 'description')
    readonly_fields = ('times_used',)
    inlines = [RedemptionInline]


@admin.register(InventoryMovement)
class InventoryMovementAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'product', 'change', 'stock_after', 'reason', 'order', 'actor')
    list_filter = ('reason',)
    search_fields = ('product__name', 'product__sku')
    list_select_related = ('product', 'order', 'actor')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('public_id', 'order', 'provider', 'amount', 'status', 'is_sandbox', 'created_at')
    list_filter = ('status', 'provider', 'is_sandbox')
    readonly_fields = [f.name for f in Payment._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
