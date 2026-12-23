"""Local development settings: SQLite by default, DEBUG on."""

from config.env import env_bool
from config.settings.base import *  # noqa: F401,F403

DEBUG = env_bool("DJANGO_DEBUG", True)

ALLOWED_HOSTS = ["*"]

INTERNAL_IPS = ["127.0.0.1"]
