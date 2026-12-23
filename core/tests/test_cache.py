"""Cache behaviour: a cached page, invalidation on write, and the backend."""

from django.conf import settings
from django.core.cache import cache

from academics.models import Student
from billing.models import Payment
from core.cache import scoped_key
from core.testing import BaseAPITestCase


class CacheBackendTests(BaseAPITestCase):
    def test_backend_follows_redis_url(self):
        backend = settings.CACHES["default"]["BACKEND"]
        if settings.REDIS_URL:
            self.assertEqual(backend, "django.core.cache.backends.redis.RedisCache")
        else:
            self.assertEqual(backend, "django.core.cache.backends.locmem.LocMemCache")

    def test_configured_backend_stores_and_increments(self):
        cache.set("nasaq:test:payload", {"a": 1}, 30)
        self.assertEqual(cache.get("nasaq:test:payload"), {"a": 1})
        cache.set("nasaq:test:counter", 1, None)
        cache.incr("nasaq:test:counter")
        self.assertEqual(cache.get("nasaq:test:counter"), 2)
        cache.delete("nasaq:test:payload")
        self.assertIsNone(cache.get("nasaq:test:payload"))


class ListCachingTests(BaseAPITestCase):
    def test_second_list_is_served_from_the_cache(self):
        self.authenticate(self.teacher_a)
        self.client.get("/api/students/")
        key = scoped_key("student", self.centre_a.id, "/api/students/")
        self.assertIsNotNone(cache.get(key))

        Student.objects.filter(pk=self.student_a.pk).update(full_name="Renamed Behind The Cache")
        response = self.client.get("/api/students/")
        names = [row["full_name"] for row in response.data["results"]]
        self.assertIn("Sara Alpha", names)
        self.assertNotIn("Renamed Behind The Cache", names)

    def test_a_write_through_the_api_invalidates_the_cached_page(self):
        self.authenticate(self.teacher_a)
        self.client.get("/api/students/")
        created = self.client.post("/api/students/", {"full_name": "New Arrival"}, format="json")
        self.assertEqual(created.status_code, 201)
        response = self.client.get("/api/students/")
        names = [row["full_name"] for row in response.data["results"]]
        self.assertIn("New Arrival", names)

    def test_a_payment_write_invalidates_the_payment_list(self):
        self.authenticate(self.teacher_a)
        first = self.client.get("/api/payments/")
        self.assertEqual(first.data["count"], 1)
        created = self.client.post(
            "/api/payments/",
            {"subscription": self.subscription_a.id, "amount": "10.00"},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        second = self.client.get("/api/payments/")
        self.assertEqual(second.data["count"], 2)

    def test_cached_pages_are_scoped_per_centre(self):
        self.authenticate(self.teacher_a)
        alpha = self.client.get("/api/students/").data
        self.authenticate(self.teacher_b)
        beta = self.client.get("/api/students/").data
        self.assertEqual(
            {row["full_name"] for row in alpha["results"]}, {"Sara Alpha", "Omar Alpha"}
        )
        self.assertEqual({row["full_name"] for row in beta["results"]}, {"Yara Beta"})

    def test_filters_are_cached_separately(self):
        self.authenticate(self.teacher_a)
        all_rows = self.client.get("/api/students/").data
        filtered = self.client.get("/api/students/?grade=Grade%2010").data
        self.assertEqual(all_rows["count"], 2)
        self.assertEqual(filtered["count"], 1)


class SummaryCachingTests(BaseAPITestCase):
    def test_summary_reports_the_centres_figures(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/reports/summary/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["students_active"], 2)
        self.assertEqual(response.data["outstanding_balance"], "400.00")

    def test_summary_is_cached_and_a_payment_invalidates_it(self):
        self.authenticate(self.teacher_a)
        first = self.client.get("/api/reports/summary/")
        self.assertEqual(first.data["outstanding_balance"], "400.00")

        Payment.objects.create(subscription=self.subscription_a, amount="100.00")

        second = self.client.get("/api/reports/summary/")
        self.assertEqual(second.data["outstanding_balance"], "300.00")

    def test_summary_is_scoped_per_centre(self):
        self.authenticate(self.teacher_b)
        response = self.client.get("/api/reports/summary/")
        self.assertEqual(response.data["students_active"], 1)
        self.assertEqual(response.data["outstanding_balance"], "700.00")

    def test_summary_requires_authentication(self):
        response = self.client.get("/api/reports/summary/")
        self.assertEqual(response.status_code, 401)
