"""Models for per-device Web Push subscriptions."""

from django.conf import settings
from django.db import models


class PushSubscription(models.Model):
    """Browser push subscription scoped to an owner and device."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="push_subscriptions",
    )
    endpoint = models.URLField(max_length=700)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    device_label = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "endpoint"],
                name="unique_push_subscription_per_owner_endpoint",
            ),
        ]

    @property
    def endpoint_host(self) -> str:
        from urllib.parse import urlparse

        return urlparse(self.endpoint).hostname or "unknown-host"

    def __str__(self) -> str:
        label = self.device_label or self.endpoint_host
        return f"{self.owner.username} ({label})"
