"""Root URL configuration."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("garage/", include("garage.urls")),
    path("", include("charging.urls")),
    path("", include("notifications.urls")),
]
