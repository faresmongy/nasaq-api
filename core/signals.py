"""Invalidate cached scopes when their data changes."""

from django.db.models.signals import post_delete, post_save

from academics.models import Attendance, Group, Session, Student
from billing.models import Payment, Subscription
from core.cache import bump_scope

# Model -> the scopes its writes retire. "reports" is the dashboard summary,
# which every one of these models feeds.
SCOPES = {
    Student: ("student", "reports"),
    Group: ("group", "reports"),
    Session: ("session", "reports"),
    Attendance: ("attendance", "reports"),
    Subscription: ("subscription", "reports"),
    Payment: ("payment", "reports"),
}


def _bump(sender, **kwargs):
    for scope in SCOPES.get(sender, ()):
        bump_scope(scope)


def connect_signals():
    for model in SCOPES:
        post_save.connect(_bump, sender=model, dispatch_uid=f"invalidate-{model.__name__}-save")
        post_delete.connect(_bump, sender=model, dispatch_uid=f"invalidate-{model.__name__}-delete")
