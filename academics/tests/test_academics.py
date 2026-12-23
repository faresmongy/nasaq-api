"""Business rules, validation, pagination, filtering and ordering."""

from datetime import date

from academics.models import Attendance, Session, Student
from core.testing import BaseAPITestCase


class AttendanceRuleTests(BaseAPITestCase):
    def test_attendance_can_be_recorded_once(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/attendance/",
            {"session": self.session_a.id, "student": self.student_a.id, "status": "present"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        record = Attendance.objects.get(pk=response.data["id"])
        self.assertEqual(record.recorded_by, self.teacher_a)

    def test_student_cannot_be_recorded_twice_in_one_session(self):
        Attendance.objects.create(session=self.session_a, student=self.student_a)
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/attendance/",
            {"session": self.session_a.id, "student": self.student_a.id, "status": "absent"},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("student", response.data["errors"])
        self.assertEqual(
            Attendance.objects.filter(session=self.session_a, student=self.student_a).count(), 1
        )

    def test_attendance_rejects_a_student_from_another_centre(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/attendance/",
            {"session": self.session_a.id, "student": self.student_b.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("student", response.data["errors"])

    def test_attendance_rejects_an_unknown_status(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/attendance/",
            {"session": self.session_a.id, "student": self.student_a.id, "status": "maybe"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("status", response.data["errors"])

    def test_session_attendance_action_lists_records(self):
        Attendance.objects.create(session=self.session_a, student=self.student_a)
        self.authenticate(self.teacher_a)
        response = self.client.get(f"/api/sessions/{self.session_a.id}/attendance/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)


class SessionRuleTests(BaseAPITestCase):
    def test_group_cannot_have_two_sessions_in_the_same_slot(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/sessions/",
            {
                "group": self.group_a.id,
                "date": self.session_a.date.isoformat(),
                "start_time": "16:00:00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("start_time", response.data["errors"])

    def test_session_rejects_another_centres_group(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/sessions/",
            {"group": self.group_b.id, "date": date.today().isoformat(), "start_time": "09:00:00"},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("group", response.data["errors"])

    def test_session_rejects_a_zero_duration(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/sessions/",
            {
                "group": self.group_a.id,
                "date": "2030-01-05",
                "start_time": "10:00:00",
                "duration_minutes": 0,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("duration_minutes", response.data["errors"])

    def test_session_accepts_a_free_slot(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/sessions/",
            {"group": self.group_a.id, "date": "2030-01-05", "start_time": "10:00:00"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Session.objects.filter(group=self.group_a).count(), 2)


class ValidationTests(BaseAPITestCase):
    def test_student_name_must_be_meaningful(self):
        self.authenticate(self.teacher_a)
        response = self.client.post("/api/students/", {"full_name": "Al"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("full_name", response.data["errors"])

    def test_group_rejects_an_admin_as_teacher(self):
        self.authenticate(self.admin)
        response = self.client.post(
            "/api/groups/",
            {
                "name": "Admin Group",
                "subject": "Maths",
                "teacher": self.admin.id,
                "monthly_fee": "100.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("teacher", response.data["errors"])

    def test_group_rejects_a_negative_fee(self):
        self.authenticate(self.teacher_a)
        response = self.client.post(
            "/api/groups/",
            {
                "name": "Free Group",
                "subject": "Maths",
                "teacher": self.teacher_a.id,
                "monthly_fee": "-10.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("monthly_fee", response.data["errors"])

    def test_missing_required_field_is_reported_by_name(self):
        self.authenticate(self.teacher_a)
        response = self.client.post("/api/students/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("full_name", response.data["errors"])
        self.assertEqual(response.data["detail"], "Validation failed.")


class PaginationTests(BaseAPITestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Student.objects.bulk_create(
            [
                Student(centre=cls.centre_a, full_name=f"Bulk Student {index:03d}")
                for index in range(130)
            ]
        )

    def test_default_page_size_is_twenty(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/students/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 20)
        self.assertEqual(response.data["count"], 132)

    def test_client_can_ask_for_a_smaller_page(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/students/?page_size=5")
        self.assertEqual(len(response.data["results"]), 5)

    def test_page_size_is_capped(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/students/?page_size=5000")
        self.assertEqual(len(response.data["results"]), 100)


class FilterSearchOrderTests(BaseAPITestCase):
    def test_filter_students_by_grade(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/students/?grade=Grade%2010")
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["full_name"], "Sara Alpha")

    def test_search_students_by_name(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/students/?search=Omar")
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["full_name"], "Omar Alpha")

    def test_order_students_descending(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/students/?ordering=-full_name")
        names = [row["full_name"] for row in response.data["results"]]
        self.assertEqual(names, ["Sara Alpha", "Omar Alpha"])

    def test_unknown_ordering_field_is_rejected(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/students/?ordering=guardian_phone")
        self.assertEqual(response.status_code, 400)

    def test_filter_payments_by_method(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/payments/?method=cash")
        self.assertEqual(response.data["count"], 1)
        response = self.client.get("/api/payments/?method=card")
        self.assertEqual(response.data["count"], 0)

    def test_filter_payments_by_date_range(self):
        self.authenticate(self.teacher_a)
        today = date.today().isoformat()
        response = self.client.get(f"/api/payments/?paid_after={today}&paid_before={today}")
        self.assertEqual(response.data["count"], 1)
        response = self.client.get("/api/payments/?paid_before=2020-01-01")
        self.assertEqual(response.data["count"], 0)

    def test_search_payments_by_student_name(self):
        self.authenticate(self.teacher_a)
        response = self.client.get("/api/payments/?search=Sara")
        self.assertEqual(response.data["count"], 1)
        response = self.client.get("/api/payments/?search=Yara")
        self.assertEqual(response.data["count"], 0)

    def test_sessions_can_be_filtered_by_date(self):
        self.authenticate(self.teacher_a)
        response = self.client.get(f"/api/sessions/?date={date.today().isoformat()}")
        self.assertEqual(response.data["count"], 1)


class SchemaAndHealthTests(BaseAPITestCase):
    def test_health_reports_ok(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "ok", "database": "ok"})

    def test_root_redirects_to_the_docs(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/api/docs/")

    def test_openapi_schema_is_served(self):
        response = self.client.get("/api/schema/")
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn("Nasaq API", body)
        self.assertIn("/api/students/", body)

    def test_swagger_ui_is_served(self):
        response = self.client.get("/api/docs/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"swagger", response.content.lower())

    def test_redoc_is_served(self):
        response = self.client.get("/api/redoc/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"redoc", response.content.lower())
