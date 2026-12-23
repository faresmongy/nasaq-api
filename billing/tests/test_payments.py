"""Money rules: a payment can never exceed the subscription balance."""

from datetime import date, timedelta
from decimal import Decimal

from billing.models import Payment, Subscription
from core.testing import BaseAPITestCase


class PaymentRuleTests(BaseAPITestCase):
    def test_payment_within_the_balance_is_accepted(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/payments/",
            {"subscription": self.subscription_a.id, "amount": "100.00", "method": "cash"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        record = Payment.objects.get(pk=response.data["id"])
        self.assertEqual(record.recorded_by, self.teacher_a)

    def test_payment_equal_to_the_remaining_balance_is_accepted(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/payments/",
            {"subscription": self.subscription_a.id, "amount": "400.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.subscription_a.remaining_balance(), Decimal("0.00"))

    def test_payment_over_the_balance_is_rejected(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/payments/",
            {"subscription": self.subscription_a.id, "amount": "400.01"},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("amount", response.data["errors"])
        self.assertEqual(Payment.objects.filter(subscription=self.subscription_a).count(), 1)

    def test_a_second_payment_cannot_overpay_the_subscription(self):
        Payment.objects.create(subscription=self.subscription_a, amount=Decimal("400.00"))
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/payments/",
            {"subscription": self.subscription_a.id, "amount": "0.01"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("amount", response.data["errors"])

    def test_zero_and_negative_amounts_are_rejected(self):
        self.authenticate(self.teacher_a)
        for amount in ["0.00", "-5.00"]:
            response = self.client.post(
                "/api/payments/",
                {"subscription": self.subscription_a.id, "amount": amount},
                format="json",
            )
            self.assertEqual(response.status_code, 400, (amount, response.data))
            self.assertIn("amount", response.data["errors"])

    def test_payment_on_a_cancelled_subscription_is_rejected(self):
        self.subscription_a.status = Subscription.Status.CANCELLED
        self.subscription_a.save(update_fields=["status"])
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/payments/",
            {"subscription": self.subscription_a.id, "amount": "10.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("subscription", response.data["errors"])

    def test_teacher_cannot_pay_another_centres_subscription(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/payments/",
            {"subscription": self.subscription_b.id, "amount": "10.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("subscription", response.data["errors"])


class SubscriptionTests(BaseAPITestCase):
    def test_balance_and_total_paid_are_reported(self):
        self.authenticate(self.teacher_a)
        response = self.client.get(f"/api/subscriptions/{self.subscription_a.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_paid"], "200.00")
        self.assertEqual(response.data["balance"], "400.00")

    def test_a_student_cannot_have_two_active_subscriptions_for_one_group(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/subscriptions/",
            {"student": self.student_a.id, "group": self.group_a.id, "price": "600.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("student", response.data["errors"])

    def test_subscription_rejects_a_group_from_another_centre(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/subscriptions/",
            {"student": self.student_a.id, "group": self.group_b.id, "price": "600.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("group", response.data["errors"])

    def test_subscription_price_must_be_positive(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/subscriptions/",
            {"student": self.student_a2.id, "group": self.group_a.id, "price": "0.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("price", response.data["errors"])

    def test_end_date_cannot_precede_start_date(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/subscriptions/",
            {
                "student": self.student_a2.id,
                "group": self.group_a.id,
                "price": "600.00",
                "started_on": date.today().isoformat(),
                "ends_on": (date.today() - timedelta(days=1)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("ends_on", response.data["errors"])
