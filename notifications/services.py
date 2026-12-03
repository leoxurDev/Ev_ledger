"""Web Push validation and best-effort DC streak notification sender."""

import json
import logging
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError
from pywebpush import WebPushException, webpush

from accounts.services import get_user_settings

from .models import PushSubscription

logger = logging.getLogger(__name__)

SUPPORTED_EXACT_HOSTS = frozenset(
    {
        "fcm.googleapis.com",
        "android.googleapis.com",
        "updates.push.services.mozilla.com",
        "push.services.mozilla.com",
        "web.push.apple.com",
        "notify.windows.com",
    }
)

SUPPORTED_HOST_SUFFIXES = (
    ".notify.windows.com",
    ".push.apple.com",
    ".push.services.mozilla.com",
)


def validate_push_endpoint(endpoint: str) -> str:
    """Validate that a Web Push endpoint uses HTTPS and a supported push provider host."""
    raw = (endpoint or "").strip()
    if not raw:
        raise ValidationError("Push endpoint URL is required.")

    parsed = urlparse(raw)
    if parsed.scheme != "https":
        raise ValidationError("Push endpoint must use HTTPS.")
    if parsed.username or parsed.password:
        raise ValidationError("Push endpoint must not include credentials.")

    host = (parsed.hostname or "").lower()
    if not host:
        raise ValidationError("Push endpoint hostname is invalid.")

    allowed = host in SUPPORTED_EXACT_HOSTS or any(
        host.endswith(suffix) and len(host) > len(suffix)
        for suffix in SUPPORTED_HOST_SUFFIXES
    )
    if not allowed:
        raise ValidationError(
            f"Unsupported push endpoint provider '{host}'."
        )
    return raw


def send_dc_streak_alert_best_effort(*, user, car, streak_count: int) -> int:
    """
    Send a best-effort Web Push alert when a car crosses the 3-DC streak threshold.

    Never raises, never logs full endpoints or private keys, and deletes expired (404/410) subscriptions.
    Returns count of notifications sent successfully.
    """
    user_settings = get_user_settings(user)
    if not user_settings.push_enabled:
        return 0

    public_key = settings.VAPID_PUBLIC_KEY
    private_key = settings.VAPID_PRIVATE_KEY
    if not public_key or not private_key:
        return 0

    subscriptions = list(
        PushSubscription.objects.filter(owner=user, is_active=True)
    )
    if not subscriptions:
        return 0

    payload = json.dumps(
        {
            "title": f"{car.name}: Use AC for your next charge",
            "body": f"DC streak reached {streak_count}/3. Reminder only — consider an AC session next.",
            "url": f"/garage/{car.pk}/",
            "tag": f"dc-streak-{car.pk}",
        }
    )

    sent_count = 0
    vapid_claims = {"sub": settings.VAPID_SUBJECT or "mailto:admin@example.com"}

    for sub in subscriptions:
        try:
            validate_push_endpoint(sub.endpoint)
        except ValidationError:
            sub.delete()
            continue

        subscription_info = {
            "endpoint": sub.endpoint,
            "keys": {
                "p256dh": sub.p256dh,
                "auth": sub.auth,
            },
        }
        try:
            webpush(
                subscription_info=subscription_info,
                data=payload,
                vapid_private_key=private_key,
                vapid_claims=vapid_claims,
                timeout=5,
            )
            sent_count += 1
        except WebPushException as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            if status_code in (404, 410):
                sub.delete()
            logger.warning(
                "Web Push delivery failed for provider %s (status=%s).",
                sub.endpoint_host,
                status_code,
            )
        except Exception:
            logger.warning(
                "Web Push delivery encountered an error for provider %s.",
                sub.endpoint_host,
            )

    return sent_count
