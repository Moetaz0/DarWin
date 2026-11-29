"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
import os

from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.http import JsonResponse
from django.urls import include, path

from .media import stored_media


def health_check(request):
    return JsonResponse({"status": "ok", "service": "DarWin API"})


urlpatterns = [
    path('', health_check, name='health-check'),
    path('admin/', admin.site.urls),
    path('api/', include('users.urls')),
    path('api/', include('buildings.urls')),
    path('api/messages/', include('messaging.urls')),
    path("media-proxy/", stored_media, name="stored-media"),
]

if settings.DEBUG and os.getenv("DARWIN_USE_MINIO", "false").lower() != "true":
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
