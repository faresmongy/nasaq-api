"""Celery application.

Workers and beat start with:

    celery -A config.celery:app worker --loglevel=info
    celery -A config.celery:app beat --loglevel=info
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("nasaq")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
