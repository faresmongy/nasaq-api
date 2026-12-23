"""Shared fixtures for the test suite.

Two centres are created on purpose: most of the permission tests assert that a
teacher in one centre can never reach a row in the other.
"""

from datetime import date, time, timedelta
from decimal import Decimal

from django.core.cache import cache
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from academics.models import Group, Session, Student
from accounts.models import Centre, Role, User
from billing.models import Payment, Subscription

PASSWORD = "Str0ngPass!2026"


class BaseAPITestCase(APITestCase):
    def setUp(self):
        # The cache outlives a test, and Redis especially would carry one test's
        # pages into the next.
        cache.clear()

    @classmethod
    def setUpTestData(cls):
        cls.centre_a = Centre.objects.create(name="Alpha Centre")
        cls.centre_b = Centre.objects.create(name="Beta Centre")

        cls.admin = User.objects.create_user(
            email="admin@example.test",
            password=PASSWORD,
            full_name="Admin Person",
            role=Role.ADMIN,
            centre=cls.centre_a,
        )
        cls.teacher_a = User.objects.create_user(
            email="teacher.a@example.test",
            password=PASSWORD,
            full_name="Teacher Alpha",
            role=Role.TEACHER,
            centre=cls.centre_a,
        )
        cls.teacher_a2 = User.objects.create_user(
            email="teacher.a2@example.test",
            password=PASSWORD,
            full_name="Teacher Alpha Two",
            role=Role.TEACHER,
            centre=cls.centre_a,
        )
        cls.teacher_b = User.objects.create_user(
            email="teacher.b@example.test",
            password=PASSWORD,
            full_name="Teacher Beta",
            role=Role.TEACHER,
            centre=cls.centre_b,
        )

        cls.student_a = Student.objects.create(
            centre=cls.centre_a, full_name="Sara Alpha", grade="Grade 10"
        )
        cls.student_a2 = Student.objects.create(
            centre=cls.centre_a, full_name="Omar Alpha", grade="Grade 11"
        )
        cls.student_b = Student.objects.create(
            centre=cls.centre_b, full_name="Yara Beta", grade="Grade 10"
        )

        cls.group_a = Group.objects.create(
            centre=cls.centre_a,
            teacher=cls.teacher_a,
            name="Alpha Maths",
            subject="Mathematics",
            monthly_fee=Decimal("600.00"),
        )
        cls.group_b = Group.objects.create(
            centre=cls.centre_b,
            teacher=cls.teacher_b,
            name="Beta Physics",
            subject="Physics",
            monthly_fee=Decimal("700.00"),
        )

        today = date.today()
        cls.session_a = Session.objects.create(
            group=cls.group_a, date=today, start_time=time(16, 0), topic="Algebra"
        )
        cls.session_b = Session.objects.create(
            group=cls.group_b, date=today, start_time=time(16, 0), topic="Optics"
        )

        cls.subscription_a = Subscription.objects.create(
            student=cls.student_a,
            group=cls.group_a,
            price=Decimal("600.00"),
            started_on=today - timedelta(days=30),
        )
        cls.subscription_b = Subscription.objects.create(
            student=cls.student_b,
            group=cls.group_b,
            price=Decimal("700.00"),
            started_on=today - timedelta(days=30),
        )

        cls.payment_a = Payment.objects.create(
            subscription=cls.subscription_a, amount=Decimal("200.00"), method=Payment.Method.CASH
        )

    def authenticate(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
        return token

    def logout_client(self):
        self.client.credentials()
