"""The query count must not grow with the number of rows."""

from decimal import Decimal

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from academics.models import Student
from billing.models import Payment, Subscription
from core.testing import BaseAPITestCase


class QueryCountTests(BaseAPITestCase):
    def _count_queries(self, url):
        cache.clear()  # a cached page would answer in zero queries and prove nothing
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.data)
        count = response.data.get("count") if isinstance(response.data, dict) else None
        return len(captured), count

    def test_subscription_list_query_count_is_flat(self):
        self.authenticate(self.teacher_a)
        small_queries, small_rows = self._count_queries("/api/subscriptions/")

        for index in range(6):
            student = Student.objects.create(
                centre=self.centre_a, full_name=f"Extra Student {index}"
            )
            Subscription.objects.create(
                student=student, group=self.group_a, price=Decimal("100.00")
            )

        large_queries, large_rows = self._count_queries("/api/subscriptions/")

        self.assertGreater(large_rows, small_rows, "the second page should hold more rows")
        self.assertEqual(
            small_queries,
            large_queries,
            f"queries grew with the row count: {small_queries} for {small_rows} rows, "
            f"{large_queries} for {large_rows} rows",
        )

    def test_payment_list_query_count_is_flat(self):
        self.authenticate(self.teacher_a)
        small_queries, small_rows = self._count_queries("/api/payments/")

        for index in range(6):
            Payment.objects.create(
                subscription=self.subscription_a,
                amount=Decimal("10.00"),
                reference=f"extra-{index}",
            )

        large_queries, large_rows = self._count_queries("/api/payments/")
        self.assertGreater(large_rows, small_rows)
        self.assertEqual(
            small_queries,
            large_queries,
            f"queries grew with the row count: {small_queries} for {small_rows} rows, "
            f"{large_queries} for {large_rows} rows",
        )

    def test_summary_query_count_is_flat(self):
        self.authenticate(self.teacher_a)
        small_queries, _ = self._count_queries("/api/reports/summary/")

        for index in range(6):
            student = Student.objects.create(
                centre=self.centre_a, full_name=f"Summary Student {index}"
            )
            Subscription.objects.create(
                student=student, group=self.group_a, price=Decimal("100.00")
            )

        large_queries, _ = self._count_queries("/api/reports/summary/")
        self.assertEqual(
            small_queries,
            large_queries,
            f"summary queries grew: {small_queries} -> {large_queries}",
        )
