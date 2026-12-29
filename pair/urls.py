"""
URL Configuration

Apart from the admin, the API and the login pages everything is served by the
single page app.
"""
from django.contrib import admin
from django.urls import path, include, re_path

from pair import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('django.contrib.auth.urls')),
    path('api/', include('api.urls')),

    path('', views.home, name='home'),
    re_path(r'^(?:tournament|new|import)(?:/.*)?$', views.home),
]
