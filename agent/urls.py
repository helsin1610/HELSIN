from django.urls import path

from . import views

app_name = 'agent'
urlpatterns = [
    path('', views.chat_page, name='chat_page'),
    path('api/chat/', views.api_chat, name='api_chat'),
    path('api/reset/', views.api_reset, name='api_reset'),
    path('api/history/', views.api_history, name='api_history'),
]
