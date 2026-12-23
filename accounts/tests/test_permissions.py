"""Role and centre isolation: the rules a reviewer will try to break."""

from academics.models import Group
from accounts.models import Role, User
from billing.models import Payment
from core.testing import PASSWORD, BaseAPITestCase


class TeacherIsolationTests(BaseAPITestCase):
    def test_teacher_list_only_returns_their_own_centre(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/students/")
        self.assertEqual(response.status_code, 200)
        names = {row["full_name"] for row in response.data["results"]}
        self.assertEqual(names, {"Sara Alpha", "Omar Alpha"})

    def test_teacher_gets_404_for_another_centres_student(self):
        self.authenticate(self.teacher_a)
        response = self.client.get(f"/api/students/{self.student_b.id}/")
        self.assertEqual(response.status_code, 404, response.data)

    def test_teacher_cannot_update_another_centres_student(self):
        self.authenticate(self.teacher_a)
        response = self.client.patch(
            f"/api/students/{self.student_b.id}/", {"full_name": "Hijacked"}, format="json"
        )
        self.assertEqual(response.status_code, 404)
        self.student_b.refresh_from_db()
        self.assertEqual(self.student_b.full_name, "Yara Beta")

    def test_teacher_cannot_delete_another_centres_student(self):
        self.authenticate(self.teacher_a)
        response = self.client.delete(f"/api/students/{self.student_b.id}/")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(type(self.student_b).objects.filter(pk=self.student_b.pk).exists())

    def test_teacher_cannot_reach_another_centres_group(self):
        self.authenticate(self.teacher_a)
        response = self.client.get(f"/api/groups/{self.group_b.id}/")
        self.assertEqual(response.status_code, 404)

    def test_teacher_cannot_reach_another_centres_session(self):
        self.authenticate(self.teacher_a)
        response = self.client.get(f"/api/sessions/{self.session_b.id}/")
        self.assertEqual(response.status_code, 404)

    def test_teacher_cannot_reach_another_centres_payment(self):
        payment_b = Payment.objects.create(
            subscription=self.subscription_b, amount=100, method=Payment.Method.CASH
        )
        self.authenticate(self.teacher_a)
        response = self.client.get(f"/api/payments/{payment_b.id}/")
        self.assertEqual(response.status_code, 404)

    def test_teacher_payment_list_excludes_other_centres(self):
        Payment.objects.create(
            subscription=self.subscription_b, amount=50, method=Payment.Method.CARD
        )
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/payments/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_teacher_cannot_move_a_student_to_another_centre(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/students/", {"full_name": "Smuggled Student"}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(User.objects.get(pk=self.teacher_a.pk).centre_id, self.centre_a.pk)

    def test_unauthenticated_requests_are_rejected(self):
        response = self.client.get("/api/students/")
        self.assertEqual(response.status_code, 401)


class AdminScopeTests(BaseAPITestCase):
    def test_admin_sees_every_centre(self):
        self.authenticate(self.admin)
        response = self.client.get("/api/students/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 3)

    def test_admin_can_create_a_teacher_in_their_centre(self):
        self.authenticate(self.admin)
        response = self.client.post(
            "/api/teachers/",
            {
                "email": "new.teacher@example.test",
                "full_name": "New Teacher",
                "password": PASSWORD,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        created = User.objects.get(email="new.teacher@example.test")
        self.assertEqual(created.role, Role.TEACHER)
        self.assertEqual(created.centre, self.centre_a)
        self.assertTrue(created.check_password(PASSWORD))

    def test_teacher_cannot_list_staff(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/teachers/")
        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_create_staff(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/teachers/",
            {"email": "sneaky@example.test", "full_name": "Sneaky", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(email="sneaky@example.test").exists())


class WritableRelationScopeTests(BaseAPITestCase):
    def test_teacher_cannot_attach_another_centres_teacher_to_a_group(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/groups/",
            {
                "name": "Smuggled Group",
                "subject": "Biology",
                "teacher": self.teacher_b.id,
                "monthly_fee": "500.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("teacher", response.data["errors"])
        self.assertFalse(Group.objects.filter(name="Smuggled Group").exists())

    def test_teacher_creates_a_group_in_their_own_centre(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/groups/",
            {
                "name": "Extra Maths",
                "subject": "Mathematics",
                "teacher": self.teacher_a2.id,
                "monthly_fee": "450.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        created = Group.objects.get(pk=response.data["id"])
        self.assertEqual(created.centre, self.centre_a)
