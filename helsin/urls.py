from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.templatetags.static import static as static_url
from django.urls import include, path
from django.views.generic import RedirectView

from products.views import home

urlpatterns = [
    path('favicon.ico', RedirectView.as_view(url=static_url('images/favicon.svg'), permanent=True)),
    path('admin/', admin.site.urls),
    path('', home, name='home'),
    path('products/', include('products.urls')),
    path('accounts/', include('accounts.urls')),
    path('', include('engagement.urls')),
    path('assistant/', include('agent.urls')),
    path('manage/dashboard/', include('dashboard.urls')),
    path('api/v1/', include('api.urls')),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
