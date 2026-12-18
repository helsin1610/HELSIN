"""DRF serializers.  Prices are exposed as whole-toman integers; nothing sensitive (addresses of other users, etc.) is serialised."""
from rest_framework import serializers

from engagement.models import Review
from products.models import Brand, Category, Order, OrderItem, OrderStatusHistory, Product, ProductImage


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ['id', 'name', 'name_en', 'slug', 'country']


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'slug']


class ProductImageSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ['url', 'alt_text']

    def get_url(self, obj):
        return obj.image.url


class MoneyField(serializers.Field):
    """Whole toman as an integer (the project's single money convention)."""
    def to_representation(self, value):
        return None if value is None else int(value)


class ProductListSerializer(serializers.ModelSerializer):
    brand = serializers.CharField(source='brand.name', default=None, read_only=True)
    category = serializers.CharField(source='category.name', read_only=True)
    price = MoneyField()
    old_price = MoneyField()
    in_stock = serializers.BooleanField(read_only=True)
    image = serializers.CharField(source='image_src', read_only=True)
    url = serializers.CharField(source='get_absolute_url', read_only=True)
    rating = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ['id', 'name', 'slug', 'sku', 'brand', 'category', 'price', 'old_price', 'in_stock', 'stock', 'image',
                  'url', 'is_sample_data', 'rating', 'review_count']

    def get_rating(self, obj):
        value = getattr(obj, 'avg_rating', None)
        return round(float(value), 1) if value is not None else None

    def get_review_count(self, obj):
        return int(getattr(obj, 'review_count', 0) or 0)


class ProductDetailSerializer(ProductListSerializer):
    gallery = ProductImageSerializer(many=True, read_only=True)

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + ['description', 'manufacturer', 'specifications', 'gallery']


class ReviewSerializer(serializers.ModelSerializer):
    user = serializers.CharField(source='user.username', read_only=True)

    class Meta:
        model = Review
        fields = ['id', 'user', 'rating', 'title', 'body', 'is_verified_purchase', 'created_at']


class ReviewCreateSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    title = serializers.CharField(max_length=100, required=False, allow_blank=True)
    body = serializers.CharField(min_length=10, max_length=1500)


class FavoriteCreateSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)


class OrderItemSerializer(serializers.ModelSerializer):
    unit_price = MoneyField()
    line_total = MoneyField()

    class Meta:
        model = OrderItem
        fields = ['product_id', 'product_name', 'sku', 'unit_price', 'quantity', 'line_total']


class StatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = ['from_status', 'to_status', 'note', 'created_at']


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    status_history = StatusHistorySerializer(many=True, read_only=True)
    subtotal = MoneyField()
    discount_total = MoneyField()
    shipping_fee = MoneyField()
    total_price = MoneyField()
    status_label = serializers.CharField(source='get_status_display', read_only=True)
    payment_status_label = serializers.CharField(source='get_payment_status_display', read_only=True)

    class Meta:
        model = Order
        fields = ['id', 'order_number', 'status', 'status_label', 'payment_status', 'payment_status_label', 'subtotal',
                  'discount_total', 'shipping_fee', 'total_price', 'coupon_code', 'shipping_method', 'created_at',
                  'items', 'status_history']


class AgentChatSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=2000)
