"""Versioned cache keys.

Every cached value is built from a scope (a model name, or ``reports``) and
that scope's current version. A write bumps the version, which retires every
key made from the old one. That gives invalidation on both Redis and the local
in-memory cache without scanning for keys.
"""

from django.core.cache import cache

VERSION_KEY = "nasaq:version:{scope}"


def _version_key(scope: str) -> str:
    return VERSION_KEY.format(scope=scope)


def scope_version(scope: str) -> int:
    key = _version_key(scope)
    version = cache.get(key)
    if version is None:
        cache.add(key, 1, None)
        version = cache.get(key, 1)
    return int(version)


def bump_scope(scope: str) -> None:
    """Retire every cached value in this scope."""
    key = _version_key(scope)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 2, None)


def scoped_key(scope: str, *parts: object) -> str:
    joined = ":".join(str(part) for part in parts)
    return f"nasaq:cache:{scope}:{scope_version(scope)}:{joined}"
