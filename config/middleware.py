"""Custom security and caching middleware."""

from django.utils.cache import add_never_cache_headers


class PrivateNoStoreMiddleware:
    """Prevent browser, proxy, or service-worker caching of private or dynamic HTML responses."""

    PUBLIC_CACHEABLE_PATHS = (
        "/manifest.webmanifest",
        "/offline/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path

        if path == "/sw.js":
            response["Cache-Control"] = "no-cache"
            return response

        if not request.user.is_authenticated and path in self.PUBLIC_CACHEABLE_PATHS:
            return response

        if request.user.is_authenticated or not path.startswith("/static/"):
            add_never_cache_headers(response)
            response["Cache-Control"] = "private, no-store, no-cache, must-revalidate, max-age=0"
            response["Pragma"] = "no-cache"
        return response
