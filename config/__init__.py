"""Make the Celery application the default one.

Without this the ``@shared_task`` decorators bind to Celery's fallback app,
which knows nothing about this project's broker or eager-mode settings.
"""

from config.celery import app as celery_app

__all__ = ("celery_app",)
