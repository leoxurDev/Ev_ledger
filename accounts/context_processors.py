"""Template context processors for app settings and metadata."""

from django.conf import settings

from config.version import APP_VERSION, STATIC_CACHE_VERSION

from .services import get_user_settings


def app_context(request):
    """Inject theme/mode preferences, version, and public VAPID key into templates."""
    user_settings = None
    if getattr(request, "user", None) and request.user.is_authenticated:
        user_settings = get_user_settings(request.user)

    return {
        "user_settings": user_settings,
        "app_version": APP_VERSION,
        "static_cache_version": STATIC_CACHE_VERSION,
        "vapid_public_key": settings.VAPID_PUBLIC_KEY,
        "vapid_configured": bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY),
    }
