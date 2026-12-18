"""REST API (v1).  Thin layer over the same selectors / services as the storefront."""
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from agent.cards import build_cards
from agent.config import load_config
from agent.security import AgentInputError, sanitize_user_message
from agent.service import build_orchestrator
from agent.tools.base import ToolContext
from engagement import selectors as engagement
from engagement.models import Favorite
from engagement.services import ReviewError, ReviewService
from products import selectors
from products.forms import CatalogFilterForm
from products.models import Brand, Category, Order, Product

from . import serializers


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    """Catalog: list (search / filter / sort / pagination), detail by slug, and nested reviews."""
    lookup_field = 'slug'
    lookup_value_regex = r'[-\w]+'

    def get_serializer_class(self):
        return serializers.ProductDetailSerializer if self.action == 'retrieve' else serializers.ProductListSerializer

    def get_queryset(self):
        base = selectors.storefront_products().prefetch_related('gallery')
        if self.action != 'list':
            return engagement.with_rating_stats(base)
        form = CatalogFilterForm(self.request.query_params)
        if not form.is_valid():
            from rest_framework.exceptions import ValidationError
            raise ValidationError({field: [str(e) for e in errors] for field, errors in form.errors.items()})
        return engagement.with_rating_stats(selectors.search_products(queryset=base, **form.filters()))

    @action(detail=True, methods=['get', 'post'], url_path='reviews', permission_classes=[AllowAny])
    def reviews(self, request, slug=None):
        product = self.get_object()
        if request.method == 'GET':
            page = self.paginate_queryset(engagement.approved_reviews(product))
            return self.get_paginated_response(serializers.ReviewSerializer(page, many=True).data)
        if not request.user.is_authenticated:
            return Response({'detail': 'Authentication required.'}, status=status.HTTP_403_FORBIDDEN)
        data = serializers.ReviewCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            review = ReviewService().submit(request.user, product, **{'title': '', **data.validated_data})
        except ReviewError as error:
            return Response({'detail': str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serializers.ReviewSerializer(review).data, status=status.HTTP_201_CREATED)


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.all()
    serializer_class = serializers.CategorySerializer
    lookup_field = 'slug'
    pagination_class = None


class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Brand.objects.filter(is_active=True)
    serializer_class = serializers.BrandSerializer
    lookup_field = 'slug'
    pagination_class = None


class FavoriteViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """The authenticated user's favorites.  ``DELETE /favorites/{product_id}/`` removes one."""
    permission_classes = [IsAuthenticated]
    lookup_field = 'product_id'
    serializer_class = serializers.FavoriteCreateSerializer

    def get_queryset(self):
        return Favorite.objects.filter(user=self.request.user)

    def list(self, request, *args, **kwargs):
        products = engagement.with_rating_stats(selectors.storefront_products().filter(favorited_by__user=request.user))
        page = self.paginate_queryset(products)
        return self.get_paginated_response(serializers.ProductListSerializer(page, many=True).data)

    def create(self, request, *args, **kwargs):
        data = serializers.FavoriteCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        product = Product.objects.filter(pk=data.validated_data['product_id'], is_available=True).first()
        if product is None:
            return Response({'detail': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)
        Favorite.objects.get_or_create(user=request.user, product=product)
        return Response({'product_id': product.pk, 'favorite': True}, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        Favorite.objects.filter(user=request.user, product_id=kwargs['product_id']).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only; the queryset is filtered to the caller, so another user's order id yields 404."""
    permission_classes = [IsAuthenticated]
    serializer_class = serializers.OrderSerializer

    def get_queryset(self):
        return (Order.objects.filter(user=self.request.user)
                .prefetch_related('items', 'status_history').order_by('-created_at'))


class AgentChatView(APIView):
    """Stateless assistant endpoint (no server-side history).  Same orchestrator, tools and limits as the web chat."""
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'agent'

    def post(self, request):
        data = serializers.AgentChatSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        config = load_config()
        try:
            message = sanitize_user_message(data.validated_data['message'], config.max_message_chars)
        except AgentInputError as error:
            return Response({'detail': str(error)}, status=status.HTTP_400_BAD_REQUEST)
        context = ToolContext(user=request.user if request.user.is_authenticated else None)
        reply = build_orchestrator(config).run(message, context, [])
        return Response({'reply': reply.text, 'products': build_cards(reply.product_ids), 'mode': reply.mode,
                         'notices': reply.notices})
