"""URL patterns for PWA manifest, service worker, offline fallback, and push API."""

from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("manifest.webmanifest", views.manifest_view, name="manifest"),
    path("sw.js", views.service_worker_view, name="service_worker"),
    path("offline/", views.offline_view, name="offline"),
    path("notifications/subscribe/", views.subscribe_view, name="subscribe"),
    path("notifications/unsubscribe/", views.unsubscribe_view, name="unsubscribe"),
    path(
        "notifications/subscriptions/<int:pk>/remove/",
        views.remove_subscription_view,
        name="remove_subscription",
    ),
]
