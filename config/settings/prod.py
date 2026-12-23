"""Production settings.

Configured so a hosted deployment works with nothing but the variables the
platform injects: the database URL, the public domain and the port. Everything
else has a safe default.
"""

import logging
import os
from pathlib import Path

from django.core.management.utils import get_random_secret_key

from config.env import env, env_bool, env_list
from config.settings.base import *  # noqa: F401,F403

DEBUG = env_bool("DJANGO_DEBUG", False)


def _persisted_secret_key() -> str:
    """Generate one key per container and share it across gunicorn workers.

    Workers are separate processes: generating a key in each would mean a token
    signed by one worker is rejected by the next. The key is created atomically
    (O_EXCL) so two workers racing cannot end up with different keys.
    """
    path = Path(env("DJANGO_SECRET_KEY_FILE", "/tmp/nasaq-api-secret-key"))
    try:
        existing = path.read_text().strip()
        if existing:
            return existing
    except FileNotFoundError:
        pass

    key = get_random_secret_key()
    try:
        handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return path.read_text().strip()
    with os.fdopen(handle, "w") as file_handle:
        file_handle.write(key)
    return key


if env("DJANGO_SECRET_KEY"):
    SECRET_KEY = env("DJANGO_SECRET_KEY")
else:
    SECRET_KEY = _persisted_secret_key()
    logging.getLogger("django").warning(
        "DJANGO_SECRET_KEY is not set. Using a key generated for this container: "
        "every restart invalidates issued tokens. Set DJANGO_SECRET_KEY to keep "
        "tokens valid across deploys."
    )

# Hosts publish the service's own domain to the service: Railway as
# RAILWAY_PUBLIC_DOMAIN, Vercel as VERCEL_PROJECT_PRODUCTION_URL (or the
# deployment-specific VERCEL_URL). None of them includes a scheme.
PUBLIC_DOMAIN = (
    env("RAILWAY_PUBLIC_DOMAIN") or env("VERCEL_PROJECT_PRODUCTION_URL") or env("VERCEL_URL")
)

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS") or [
    host for host in ("localhost", "127.0.0.1", "[::1]", PUBLIC_DOMAIN) if host
]

CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS") or (
    [f"https://{PUBLIC_DOMAIN}"] if PUBLIC_DOMAIN else []
)

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = int(env("DJANGO_HSTS_SECONDS", "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
# The host probes /api/health/ over plain HTTP from inside its network, so that
# one path skips the HTTPS redirect. Django matches these patterns against the
# request path with the leading slash removed.
SECURE_REDIRECT_EXEMPT = env_list("DJANGO_SECURE_REDIRECT_EXEMPT", "api/health/")
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
