"""Login and registration are rate limited, and the rates are configurable."""

from django.conf import settings
from django.core.cache import cache

from core.testing import BaseAPITestCase


class ThrottleTests(BaseAPITestCase):
    def _limit(self, scope):
        return int(str(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"][scope]).split("/")[0])

    def test_login_is_rate_limited(self):
        limit = self._limit("auth")
        cache.clear()
        statuses = []
        for _ in range(limit + 1):
            response = self.client.post(
                "/api/auth/login/",
                {"email": "teacher.a@example.test", "password": "WrongPass!2026"},
                format="json",
            )
            statuses.append(response.status_code)
        self.assertEqual(statuses[-1], 429, statuses)
        self.assertIn(401, statuses, "the attempts before the limit should be normal rejections")

    def test_registration_is_rate_limited(self):
        limit = self._limit("auth")
        cache.clear()
        statuses = []
        for index in range(limit + 1):
            response = self.client.post(
                "/api/auth/register/",
                {
                    "centre_name": f"Centre {index}",
                    "full_name": "Someone",
                    "email": f"someone{index}@example.test",
                    "password": "Str0ngPass!2026",
                },
                format="json",
            )
            statuses.append(response.status_code)
        self.assertEqual(statuses[-1], 429, statuses)

    def test_global_rates_are_configured_and_overridable(self):
        rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        for scope in ("anon", "user", "auth"):
            self.assertIn(scope, rates)
            self.assertRegex(str(rates[scope]), r"^\d+/(s|sec|second|m|min|minute|h|hour|d|day)$")
