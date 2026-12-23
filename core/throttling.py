"""Throttling that cannot be escaped by rotating a header.

DRF's stock throttle identifies an anonymous client by concatenating the whole
``X-Forwarded-For`` header with the remote address. Any client can send that
header, so rotating it produces a new identity per request and no limit is ever
reached. This module resolves the client address the way the deployment is
actually wired: it trusts the header only when the deployment declares how many
proxies sit in front of the app, and it prefers the header the platform sets
itself, which a client cannot overwrite.
"""

from django.conf import settings
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle


def client_ident(request) -> str:
    """The client's address, as far as the deployment's proxy chain allows."""
    remote_addr = request.META.get("REMOTE_ADDR", "")
    num_proxies = int(getattr(settings, "THROTTLE_NUM_PROXIES", 0) or 0)
    if num_proxies <= 0:
        # No trusted proxy: forwarded headers are attacker-controlled, ignore them.
        return remote_addr

    for header in getattr(settings, "THROTTLE_TRUSTED_HEADERS", ()):
        raw = request.META.get("HTTP_" + header.upper().replace("-", "_"))
        if not raw:
            continue
        parts = [part.strip() for part in raw.split(",") if part.strip()]
        if not parts:
            continue
        # The right-most entries are the ones the trusted proxies appended; the
        # left-hand ones are whatever the client sent and must not be believed.
        return parts[-min(num_proxies, len(parts))]
    return remote_addr


class TrustedProxyAnonThrottle(AnonRateThrottle):
    def get_ident(self, request):
        return client_ident(request)


class TrustedProxyScopedThrottle(ScopedRateThrottle):
    def get_ident(self, request):
        return client_ident(request)
