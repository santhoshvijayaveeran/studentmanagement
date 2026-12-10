"""
URL configuration for studentmanagement project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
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
from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

from studentmanagement.health import healthz

urlpatterns = [
    path('healthz/', healthz, name='healthz'),
    path('', RedirectView.as_view(url='/students/', permanent=False)),
    path('login/', RedirectView.as_view(url='/students/login/', permanent=False)),
    path('logout/', RedirectView.as_view(url='/students/logout/', permanent=False)),
    path('register/', RedirectView.as_view(url='/students/register/', permanent=False)),
    path('admin/', admin.site.urls),
    path('notifications/', include('notifications.urls')),
    path('students/', include('students.urls')),
    path('erp/', include('erp.urls')),
]
