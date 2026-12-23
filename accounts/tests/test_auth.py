"""Authentication: register, login, refresh, logout, profile."""

from accounts.models import Centre, Role, User
from core.testing import PASSWORD, BaseAPITestCase


class RegistrationTests(BaseAPITestCase):
    def test_register_creates_centre_and_admin(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "centre_name": "New Tutoring Centre",
                "centre_phone": "+20 100 111 2222",
                "full_name": "New Owner",
                "email": "Owner@Example.test",
                "password": PASSWORD,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["role"], Role.ADMIN)
        user = User.objects.get(email="owner@example.test")
        self.assertEqual(user.centre.name, "New Tutoring Centre")
        self.assertEqual(user.centre.slug, "new-tutoring-centre")
        self.assertTrue(user.check_password(PASSWORD))

    def test_register_rejects_weak_password(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "centre_name": "Weak Centre",
                "full_name": "Weak Owner",
                "email": "weak@example.test",
                "password": "12345678",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data["errors"])
        self.assertFalse(Centre.objects.filter(name="Weak Centre").exists())

    def test_register_rejects_duplicate_email(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "centre_name": "Copy Centre",
                "full_name": "Copy Owner",
                "email": "TEACHER.A@example.test",
                "password": PASSWORD,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data["errors"])

    def test_register_requires_centre_name(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "full_name": "No Centre",
                "email": "nocentre@example.test",
                "password": PASSWORD,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("centre_name", response.data["errors"])


class LoginTests(BaseAPITestCase):
    def test_login_returns_tokens_and_profile(self):
        response = self.client.post(
            "/api/auth/login/",
            {"email": "teacher.a@example.test", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["email"], "teacher.a@example.test")
        self.assertEqual(response.data["user"]["role"], Role.TEACHER)

    def test_login_rejects_wrong_password(self):
        response = self.client.post(
            "/api/auth/login/",
            {"email": "teacher.a@example.test", "password": "WrongPass!2026"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertIn("detail", response.data)

    def test_login_is_case_insensitive_on_email(self):
        response = self.client.post(
            "/api/auth/login/",
            {"email": "Teacher.A@Example.test", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)


class TokenLifecycleTests(BaseAPITestCase):
    def test_refresh_returns_a_new_access_token(self):
        login = self.client.post(
            "/api/auth/login/",
            {"email": "teacher.a@example.test", "password": PASSWORD},
            format="json",
        )
        response = self.client.post(
            "/api/auth/refresh/", {"refresh": login.data["refresh"]}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("access", response.data)

    def test_logout_blacklists_the_refresh_token(self):
        login = self.client.post(
            "/api/auth/login/",
            {"email": "teacher.a@example.test", "password": PASSWORD},
            format="json",
        )
        refresh = login.data["refresh"]
        access = login.data["access"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        logout = self.client.post("/api/auth/logout/", {"refresh": refresh}, format="json")
        self.assertEqual(logout.status_code, 204, logout.data)

        replay = self.client.post("/api/auth/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(replay.status_code, 401, replay.data)

    def test_logout_rejects_a_garbage_token(self):
        self.authenticate(self.teacher_a)
        response = self.client.post("/api/auth/logout/", {"refresh": "not-a-token"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("refresh", response.data["errors"])

    def test_logout_requires_authentication(self):
        response = self.client.post("/api/auth/logout/", {"refresh": "x"}, format="json")
        self.assertEqual(response.status_code, 401)


class ProfileTests(BaseAPITestCase):
    def test_me_returns_the_signed_in_user(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], "teacher.a@example.test")
        self.assertEqual(response.data["centre_name"], "Alpha Centre")

    def test_me_requires_authentication(self):
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 401)
        self.assertIn("detail", response.data)
