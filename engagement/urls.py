from django.urls import path

from . import views

app_name = 'engagement'
urlpatterns = [
    path('favorites/', views.favorites_list, name='favorites'),
    path('favorites/toggle/<int:product_id>/', views.favorite_toggle, name='favorite_toggle'),
    path('compare/', views.compare_view, name='compare'),
    path('compare/add/<int:product_id>/', views.compare_add, name='compare_add'),
    path('compare/remove/<int:product_id>/', views.compare_remove, name='compare_remove'),
    path('compare/clear/', views.compare_clear, name='compare_clear'),
    path('reviews/add/<int:product_id>/', views.review_create, name='review_create'),
]
