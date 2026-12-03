"""Views for PWA manifest, service worker, offline fallback, and push subscriptions."""

import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.views.decorators.http import require_GET, require_POST

from accounts.services import get_user_settings
from config.version import STATIC_CACHE_VERSION

from .models import PushSubscription
from .services import validate_push_endpoint


@require_GET
def manifest_view(request):
    """Serve the installable PWA Web App Manifest."""
    manifest = {
        "name": "EV Charge Log",
        "short_name": "EV Log",
        "description": "Private Indian EV charging, tariff, cycle, and DC streak logbook.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#0b1116",
        "theme_color": "#0d9488",
        "icons": [
            {
                "src": static("icons/icon-192.png"),
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": static("icons/icon-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": static("icons/icon-maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    return JsonResponse(
        manifest,
        content_type="application/manifest+json",
    )


@require_GET
def service_worker_view(request):
    """Serve the root-scoped service worker that caches only public static assets and offline fallback."""
    precache_urls = [
        "/offline/",
        "/manifest.webmanifest",
        static("css/app.css"),
        static("js/app.js"),
        static("js/push.js"),
        static("fonts/Inter-Regular.woff2"),
        static("fonts/Inter-Medium.woff2"),
        static("fonts/Inter-SemiBold.woff2"),
        static("fonts/Inter-Bold.woff2"),
        static("icons/icon-192.png"),
        static("icons/icon-512.png"),
        static("icons/icon-maskable-512.png"),
    ]
    sw_source = render(
        request,
        "notifications/sw.js",
        {
            "cache_name": STATIC_CACHE_VERSION,
            "precache_urls_json": json.dumps(precache_urls),
            "offline_url": "/offline/",
        },
        content_type="application/javascript",
    )
    sw_source["Service-Worker-Allowed"] = "/"
    sw_source["Cache-Control"] = "no-cache"
    return sw_source


@require_GET
def offline_view(request):
    """Public offline fallback page; never serves or implies offline private data writes."""
    return render(request, "notifications/offline.html")


@login_required
@require_POST
def subscribe_view(request):
    """Register or reactivate a browser Web Push subscription for the current user."""
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    endpoint_raw = payload.get("endpoint", "")
    keys = payload.get("keys") or {}
    p256dh = (keys.get("p256dh") or "").strip()
    auth = (keys.get("auth") or "").strip()
    device_label = (payload.get("device_label") or "").strip()[:120]

    try:
        endpoint = validate_push_endpoint(endpoint_raw)
    except ValidationError as exc:
        return JsonResponse({"error": exc.message}, status=400)

    if not p256dh or not auth:
        return JsonResponse({"error": "Subscription keys (p256dh and auth) are required."}, status=400)

    sub, _ = PushSubscription.objects.update_or_create(
        owner=request.user,
        endpoint=endpoint,
        defaults={
            "p256dh": p256dh,
            "auth": auth,
            "device_label": device_label,
            "is_active": True,
        },
    )
    user_settings = get_user_settings(request.user)
    if not user_settings.push_enabled:
        user_settings.push_enabled = True
        user_settings.save(update_fields=["push_enabled", "updated_at"])

    return JsonResponse(
        {
            "status": "subscribed",
            "id": sub.id,
            "host": sub.endpoint_host,
        },
        status=201,
    )


@login_required
@require_POST
def unsubscribe_view(request):
    """Disable/remove a device push subscription by endpoint for the current user."""
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    endpoint = (payload.get("endpoint") or "").strip()
    if not endpoint:
        return JsonResponse({"error": "Endpoint is required."}, status=400)

    deleted, _ = PushSubscription.objects.filter(
        owner=request.user,
        endpoint=endpoint,
    ).delete()

    return JsonResponse({"status": "unsubscribed", "removed": deleted})


@login_required
@require_POST
def remove_subscription_view(request, pk: int):
    """Remove a saved push subscription from Settings."""
    sub = get_object_or_404(PushSubscription, pk=pk, owner=request.user)
    host = sub.endpoint_host
    sub.delete()
    messages.success(request, f"Removed push subscription for {host}.")
    return redirect("accounts:settings")
