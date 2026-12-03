from django.contrib import admin

from .models import PushSubscription


@admin.register(PushSubscription)
class PushSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("owner", "device_label", "endpoint_host", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("owner__username", "device_label")
    exclude = ("endpoint", "p256dh", "auth")
