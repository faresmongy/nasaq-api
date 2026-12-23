"""The payment balance check runs under a row lock."""

from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext

from core.testing import BaseAPITestCase


class PaymentLockTests(BaseAPITestCase):
    def test_creating_a_payment_locks_the_subscription_row(self):
        if connection.vendor != "postgresql":
            self.skipTest("row locks are a PostgreSQL behaviour")
        self.authenticate(self.teacher_a)
        with CaptureQueriesContext(connection) as captured:
            response = self.client.post(
                "/api/payments/",
                {"subscription": self.subscription_a.id, "amount": "10.00"},
                format="json",
            )
        self.assertEqual(response.status_code, 201, response.data)
        statements = " ".join(query["sql"] for query in captured.captured_queries).upper()
        self.assertIn("FOR UPDATE", statements)

    def test_a_second_payment_cannot_overpay_after_the_first_commits(self):
        self.authenticate(self.teacher_a)
        first = self.client.post(
            "/api/payments/",
            {"subscription": self.subscription_a.id, "amount": "400.00"},
            format="json",
        )
        self.assertEqual(first.status_code, 201, first.data)
        self.subscription_a.refresh_from_db()
        self.assertEqual(self.subscription_a.remaining_balance(), Decimal("0.00"))

        second = self.client.post(
            "/api/payments/",
            {"subscription": self.subscription_a.id, "amount": "1.00"},
            format="json",
        )
        self.assertEqual(second.status_code, 400, second.data)
        self.assertIn("amount", second.data["errors"])

    def test_editing_a_payment_also_checks_under_the_lock(self):
        if connection.vendor != "postgresql":
            self.skipTest("row locks are a PostgreSQL behaviour")
        self.authenticate(self.teacher_a)
        with CaptureQueriesContext(connection) as captured:
            response = self.client.patch(
                f"/api/payments/{self.payment_a.id}/", {"amount": "150.00"}, format="json"
            )
        self.assertEqual(response.status_code, 200, response.data)
        statements = " ".join(query["sql"] for query in captured.captured_queries).upper()
        self.assertIn("FOR UPDATE", statements)
