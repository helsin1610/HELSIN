from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register('products', views.ProductViewSet, basename='product')
router.register('categories', views.CategoryViewSet, basename='category')
router.register('brands', views.BrandViewSet, basename='brand')
router.register('favorites', views.FavoriteViewSet, basename='favorite')
router.register('orders', views.OrderViewSet, basename='order')

app_name = 'api'
urlpatterns = [
    path('agent/chat/', views.AgentChatView.as_view(), name='agent_chat'),
    path('', include(router.urls)),
]
