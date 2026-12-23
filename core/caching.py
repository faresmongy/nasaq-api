"""Response caching for the read-heavy list endpoints."""

from django.conf import settings
from django.core.cache import cache
from rest_framework.response import Response

from core.cache import scoped_key


class CachedListMixin:
    """Cache a list response per centre and per query string.

    The key includes the requester's centre and the full query string, so a
    teacher can never be served another centre's page, and a different filter,
    page or ordering is a different entry. Writes bump the scope version, which
    is what stops a stale page surviving a change.
    """

    cache_scope: str = ""

    def list(self, request, *args, **kwargs):
        scope = self.cache_scope or getattr(self, "basename", "list")
        centre = getattr(request.user, "centre_id", None) or "all"
        key = scoped_key(scope, centre, request.get_full_path())
        cached = cache.get(key)
        if cached is not None:
            return Response(cached)
        response = super().list(request, *args, **kwargs)
        cache.set(key, response.data, settings.CACHE_TTL_SECONDS)
        return response
