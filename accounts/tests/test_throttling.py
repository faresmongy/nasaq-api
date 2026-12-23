"""Login and registration are rate limited, and rotating a header does not help."""

from django.conf import settings
from django.core.cache import cache
from django.test import RequestFactory, override_settings

from core.testing import BaseAPITestCase
from core.throttling import client_ident


def auth_limit():
    return int(str(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["auth"]).split("/")[0])


class ThrottleTests(BaseAPITestCase):
    def _limit(self, scope):
        return int(str(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"][scope]).split("/")[0])

    def test_login_is_rate_limited(self):
        limit = auth_limit()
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
        limit = auth_limit()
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


class ForwardedHeaderTests(BaseAPITestCase):
    """A rotating X-Forwarded-For must not buy extra attempts."""

    def test_rotating_forwarded_for_is_still_throttled(self):
        limit = auth_limit()
        cache.clear()
        statuses = []
        for index in range(limit + 5):
            response = self.client.post(
                "/api/auth/login/",
                {"email": "teacher.a@example.test", "password": "WrongPass!2026"},
                format="json",
                HTTP_X_FORWARDED_FOR=f"203.0.113.{index}",
            )
            statuses.append(response.status_code)
        self.assertEqual(statuses[-1], 429, statuses)
        self.assertEqual(statuses.count(429), 5, statuses)

    @override_settings(THROTTLE_NUM_PROXIES=1, THROTTLE_TRUSTED_HEADERS=("x-vercel-forwarded-for",))
    def test_a_trusted_platform_header_wins_over_a_spoofed_one(self):
        limit = auth_limit()
        cache.clear()
        statuses = []
        for index in range(limit + 5):
            response = self.client.post(
                "/api/auth/login/",
                {"email": "teacher.a@example.test", "password": "WrongPass!2026"},
                format="json",
                HTTP_X_VERCEL_FORWARDED_FOR="198.51.100.7",
                HTTP_X_FORWARDED_FOR=f"203.0.113.{index}",
            )
            statuses.append(response.status_code)
        self.assertEqual(statuses[-1], 429, statuses)


class ClientIdentTests(BaseAPITestCase):
    def _request(self, **headers):
        request = RequestFactory().post("/api/auth/login/", **headers)
        return request

    def test_no_proxy_configured_ignores_the_forwarded_header(self):
        request = self._request(HTTP_X_FORWARDED_FOR="203.0.113.9", REMOTE_ADDR="10.0.0.1")
        self.assertEqual(client_ident(request), "10.0.0.1")

    @override_settings(THROTTLE_NUM_PROXIES=1)
    def test_one_proxy_uses_the_value_the_proxy_appended(self):
        request = self._request(HTTP_X_FORWARDED_FOR="203.0.113.9, 198.51.100.4")
        self.assertEqual(client_ident(request), "198.51.100.4")

    @override_settings(THROTTLE_NUM_PROXIES=2)
    def test_two_proxies_skip_the_last_hop(self):
        request = self._request(HTTP_X_FORWARDED_FOR="203.0.113.9, 198.51.100.4, 10.0.0.2")
        self.assertEqual(client_ident(request), "198.51.100.4")

    @override_settings(THROTTLE_NUM_PROXIES=1, THROTTLE_TRUSTED_HEADERS=("x-vercel-forwarded-for",))
    def test_the_platform_header_is_preferred(self):
        request = self._request(
            HTTP_X_VERCEL_FORWARDED_FOR="198.51.100.7",
            HTTP_X_FORWARDED_FOR="203.0.113.9",
        )
        self.assertEqual(client_ident(request), "198.51.100.7")
