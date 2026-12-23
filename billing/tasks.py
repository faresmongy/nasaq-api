"""Background work: overdue subscriptions and payment reminders.

Every task is a plain ``@shared_task``, so a worker can run it, and the test
suite or a local run can call it directly without one.
"""

import logging
from datetime import timedelta
from decimal import Decimal

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db.models import DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from billing.models import Subscription

logger = logging.getLogger(__name__)

GRACE_DAYS = 30
REMINDER_BATCH = 50


def _with_paid(queryset):
    return queryset.annotate(
        paid=Coalesce(
            Sum("payments__amount"),
            Value(Decimal("0.00")),
            output_field=DecimalField(max_digits=10, decimal_places=2),
        )
    )


@shared_task
def mark_overdue_subscriptions(grace_days: int = GRACE_DAYS) -> int:
    """Flag active subscriptions that are still unpaid after the grace period."""
    cutoff = timezone.localdate() - timedelta(days=grace_days)
    candidates = _with_paid(
        Subscription.objects.filter(status=Subscription.Status.ACTIVE, started_on__lte=cutoff)
    )
    marked = 0
    for subscription in candidates:
        if subscription.price - subscription.paid > 0:
            subscription.status = Subscription.Status.OVERDUE
            subscription.save(update_fields=["status", "updated_at"])
            marked += 1
    logger.info("mark_overdue_subscriptions marked %s subscriptions", marked)
    return marked


@shared_task
def send_payment_reminder(subscription_id: int) -> dict:
    """Email one guardian about an outstanding balance."""
    try:
        subscription = Subscription.objects.select_related("student", "group").get(
            pk=subscription_id
        )
    except Subscription.DoesNotExist:
        return {"subscription": subscription_id, "sent": False, "reason": "missing"}

    if subscription.status not in {Subscription.Status.ACTIVE, Subscription.Status.OVERDUE}:
        return {"subscription": subscription_id, "sent": False, "reason": "not billable"}

    balance = subscription.remaining_balance()
    if balance <= Decimal("0.00"):
        return {"subscription": subscription_id, "sent": False, "reason": "paid"}

    student = subscription.student
    send_mail(
        f"Payment reminder: {subscription.group.name}",
        (
            f"Hello {student.guardian_name or 'there'},\n\n"
            f"{student.full_name} still owes {balance} for {subscription.group.name} "
            f"(total {subscription.price}).\n\n"
            "Please contact the centre to settle it.\n"
        ),
        settings.DEFAULT_FROM_EMAIL,
        [settings.BILLING_REMINDER_EMAIL],
        fail_silently=False,
    )
    subscription.last_reminder_at = timezone.now()
    subscription.save(update_fields=["last_reminder_at", "updated_at"])
    return {"subscription": subscription_id, "sent": True, "balance": str(balance)}


@shared_task
def daily_billing_run(grace_days: int = GRACE_DAYS, limit: int = REMINDER_BATCH) -> dict:
    """The beat job: mark what is overdue, then remind whoever still owes."""
    marked = mark_overdue_subscriptions(grace_days=grace_days)

    billable = (
        _with_paid(
            Subscription.objects.filter(
                Q(status=Subscription.Status.ACTIVE) | Q(status=Subscription.Status.OVERDUE)
            )
        )
        .select_related("student", "group")
        .order_by("started_on")[:limit]
    )
    reminders = 0
    for subscription in billable:
        if subscription.price - subscription.paid <= 0:
            continue
        if send_payment_reminder(subscription.pk).get("sent"):
            reminders += 1
    logger.info("daily_billing_run marked %s overdue, sent %s reminders", marked, reminders)
    return {"marked_overdue": marked, "reminders_sent": reminders}
