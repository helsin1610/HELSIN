from django.urls import path

from . import views

app_name = 'products'
urlpatterns = [
    path('', views.catalog, name='catalog'),
    path('cart/', views.cart_detail, name='cart'),
    path('cart/add/<int:product_id>/', views.cart_add, name='cart_add'),
    path('cart/update/<int:product_id>/', views.cart_update, name='cart_update'),
    path('cart/remove/<int:product_id>/', views.cart_remove, name='cart_remove'),
    path('cart/coupon/', views.cart_coupon, name='cart_coupon'),
    path('checkout/', views.checkout, name='checkout'),
    path('orders/', views.my_orders, name='my_orders'),
    path('orders/<int:order_id>/', views.order_detail, name='order_detail'),
    path('orders/<int:order_id>/success/', views.order_success, name='order_success'),
    path('orders/<int:order_id>/cancel/', views.order_cancel, name='order_cancel'),
    path('orders/<int:order_id>/pay/', views.payment_start, name='payment_start'),
    path('payments/sandbox/<uuid:public_id>/', views.sandbox_gateway, name='sandbox_gateway'),
    path('payments/sandbox/<uuid:public_id>/callback/', views.sandbox_callback, name='sandbox_callback'),
    # Kept last: the original catch-all product detail route.
    path('<slug:slug>/', views.detail, name='detail'),
]
