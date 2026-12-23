"""The background tasks, called directly the way a worker would run them."""

from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core import mail

from academics.models import Group, Student
from billing.models import Payment, Subscription
from billing.tasks import daily_billing_run, mark_overdue_subscriptions, send_payment_reminder
from core.testing import BaseAPITestCase

TODAY = date.today()


def start_days_ago(subscription, days):
    """Move a subscription's start date without touching the fixture."""
    Subscription.objects.filter(pk=subscription.pk).update(started_on=TODAY - timedelta(days=days))
    subscription.refresh_from_db()
    return subscription


class OverdueTests(BaseAPITestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # subscription_a: 200 of 600 paid, started 45 days ago -> overdue.
        start_days_ago(cls.subscription_a, 45)
        # subscription_b: unpaid but only 5 days old -> inside the grace period.
        start_days_ago(cls.subscription_b, 5)

        cls.old_unpaid = Subscription.objects.create(
            student=cls.student_a2,
            group=cls.group_a,
            price=Decimal("500.00"),
            started_on=TODAY - timedelta(days=45),
        )
        cls.paid_group = Group.objects.create(
            centre=cls.centre_a,
            teacher=cls.teacher_a2,
            name="Alpha Chemistry",
            subject="Chemistry",
            monthly_fee=Decimal("300.00"),
        )
        cls.settled_student = Student.objects.create(centre=cls.centre_a, full_name="Settled Alpha")
        cls.settled = Subscription.objects.create(
            student=cls.settled_student,
            group=cls.paid_group,
            price=Decimal("300.00"),
            started_on=TODAY - timedelta(days=60),
        )
        Payment.objects.create(subscription=cls.settled, amount=Decimal("300.00"))

    def test_marks_only_unpaid_subscriptions_past_the_grace_period(self):
        marked = mark_overdue_subscriptions()
        self.assertEqual(marked, 2)

        for subscription in (
            self.subscription_a,
            self.old_unpaid,
            self.subscription_b,
            self.settled,
        ):
            subscription.refresh_from_db()

        self.assertEqual(self.subscription_a.status, Subscription.Status.OVERDUE)
        self.assertEqual(self.old_unpaid.status, Subscription.Status.OVERDUE)
        self.assertEqual(self.subscription_b.status, Subscription.Status.ACTIVE)
        self.assertEqual(self.settled.status, Subscription.Status.ACTIVE)

    def test_grace_period_is_configurable(self):
        self.assertEqual(mark_overdue_subscriptions(grace_days=90), 0)

    def test_running_twice_is_idempotent(self):
        self.assertEqual(mark_overdue_subscriptions(), 2)
        self.assertEqual(mark_overdue_subscriptions(), 0)


class ReminderTests(BaseAPITestCase):
    def test_reminder_emails_the_guardian_and_records_the_time(self):
        result = send_payment_reminder(self.subscription_a.id)
        self.assertTrue(result["sent"])
        self.assertEqual(result["balance"], "400.00")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Alpha Maths", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, [settings.BILLING_REMINDER_EMAIL])

        self.subscription_a.refresh_from_db()
        self.assertIsNotNone(self.subscription_a.last_reminder_at)

    def test_no_reminder_when_the_subscription_is_paid(self):
        Payment.objects.create(subscription=self.subscription_a, amount=Decimal("400.00"))
        result = send_payment_reminder(self.subscription_a.id)
        self.assertFalse(result["sent"])
        self.assertEqual(result["reason"], "paid")
        self.assertEqual(len(mail.outbox), 0)

    def test_no_reminder_for_a_cancelled_subscription(self):
        self.subscription_a.status = Subscription.Status.CANCELLED
        self.subscription_a.save(update_fields=["status"])
        result = send_payment_reminder(self.subscription_a.id)
        self.assertFalse(result["sent"])
        self.assertEqual(result["reason"], "not billable")

    def test_missing_subscription_is_reported_not_raised(self):
        result = send_payment_reminder(999999)
        self.assertFalse(result["sent"])
        self.assertEqual(result["reason"], "missing")


class DailyRunTests(BaseAPITestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # One subscription past the grace period, one still inside it.
        start_days_ago(cls.subscription_a, 45)
        start_days_ago(cls.subscription_b, 5)

    def test_daily_run_marks_the_overdue_and_reminds_everyone_who_owes(self):
        result = daily_billing_run()
        self.assertEqual(result["marked_overdue"], 1)
        self.assertEqual(result["reminders_sent"], 2)
        self.assertEqual(len(mail.outbox), 2)

        self.subscription_a.refresh_from_db()
        self.assertEqual(self.subscription_a.status, Subscription.Status.OVERDUE)
        self.assertIsNotNone(self.subscription_a.last_reminder_at)

    def test_tasks_run_inline_when_no_broker_is_configured(self):
        if settings.CELERY_BROKER_URL.startswith(("redis://", "rediss://")):
            self.skipTest("a real broker is configured")
        self.assertTrue(settings.CELERY_TASK_ALWAYS_EAGER)

    def test_delay_runs_the_task_without_a_worker(self):
        if not settings.CELERY_TASK_ALWAYS_EAGER:
            self.skipTest("a real broker is configured")
        result = send_payment_reminder.delay(self.subscription_a.id).get()
        self.assertTrue(result["sent"])
