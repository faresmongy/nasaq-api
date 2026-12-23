"""Create a small, obviously fake dataset so a reviewer can click around.

Run:  python manage.py seed_demo

Every name below is invented; the accounts use the reserved .test domain so
nothing can be delivered if a mail is ever sent by mistake.
"""

from datetime import date, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from academics.models import Attendance, Group, Session, Student
from accounts.models import Centre, Role, User
from billing.models import Payment, Subscription

DEMO_PASSWORD = "NasaqDemo!2026"


class Command(BaseCommand):
    help = "Seed two demo centres with teachers, students, sessions and payments."

    @transaction.atomic
    def handle(self, *args, **options):
        main_centre, _ = Centre.objects.get_or_create(
            slug="nasaq-demo-centre",
            defaults={
                "name": "Nasaq Demo Centre",
                "phone": "+20 100 000 0001",
                "address": "Demo Street 1",
            },
        )
        second_centre, _ = Centre.objects.get_or_create(
            slug="second-demo-centre",
            defaults={
                "name": "Second Demo Centre",
                "phone": "+20 100 000 0002",
                "address": "Demo Street 2",
            },
        )

        self._user("admin@nasaq.test", "Dina Demo (admin)", Role.ADMIN, main_centre)
        mona = self._user("mona@nasaq.test", "Mona Demo", Role.TEACHER, main_centre)
        hassan = self._user("hassan@nasaq.test", "Hassan Demo", Role.TEACHER, main_centre)
        nadia = self._user("nadia@nasaq.test", "Nadia Demo", Role.TEACHER, second_centre)

        students = [
            self._student(main_centre, "Sara Demo", "Grade 10", "Amina Demo", "+20 100 000 0101"),
            self._student(main_centre, "Omar Demo", "Grade 10", "Tarek Demo", "+20 100 000 0102"),
            self._student(main_centre, "Yara Demo", "Grade 11", "Hala Demo", "+20 100 000 0103"),
            self._student(main_centre, "Kareem Demo", "Grade 11", "Samir Demo", "+20 100 000 0104"),
            self._student(main_centre, "Nour Demo", "Grade 12", "Rania Demo", "+20 100 000 0105"),
            self._student(main_centre, "Ziad Demo", "Grade 12", "Hany Demo", "+20 100 000 0106"),
        ]
        other_students = [
            self._student(
                second_centre, "Farida Demo", "Grade 9", "Laila Demo", "+20 100 000 0201"
            ),
            self._student(second_centre, "Adel Demo", "Grade 9", "Maged Demo", "+20 100 000 0202"),
        ]

        maths = self._group(
            main_centre, mona, "Saturday Maths", "Mathematics", "Grade 10", "600.00"
        )
        physics = self._group(main_centre, mona, "Sunday Physics", "Physics", "Grade 11", "650.00")
        chemistry = self._group(
            main_centre, hassan, "Monday Chemistry", "Chemistry", "Grade 12", "700.00"
        )
        other_group = self._group(
            second_centre, nadia, "Evening Maths", "Mathematics", "Grade 9", "500.00"
        )

        today = date.today()
        sessions = []
        for week in range(2):
            sessions.append(
                self._session(maths, today - timedelta(days=7 * week), time(16, 0), "Algebra")
            )
            sessions.append(
                self._session(
                    physics, today - timedelta(days=7 * week + 1), time(18, 0), "Kinematics"
                )
            )
            sessions.append(
                self._session(
                    chemistry, today - timedelta(days=7 * week + 2), time(17, 30), "Organic"
                )
            )

        for index, session in enumerate(sessions):
            group_students = {
                maths.id: students[0:2],
                physics.id: students[2:4],
                chemistry.id: students[4:6],
            }[session.group_id]
            for offset, student in enumerate(group_students):
                Attendance.objects.get_or_create(
                    session=session,
                    student=student,
                    defaults={
                        "status": Attendance.Status.PRESENT
                        if (index + offset) % 4
                        else Attendance.Status.ABSENT,
                        "recorded_by": session.group.teacher,
                    },
                )

        pairs = [
            (students[0], maths, "600.00", ["600.00"]),
            (students[1], maths, "600.00", ["300.00"]),
            (students[2], physics, "650.00", ["650.00", "0.00"]),
            (students[3], physics, "650.00", ["200.00"]),
            (students[4], chemistry, "700.00", ["700.00"]),
            (students[5], chemistry, "700.00", []),
            (other_students[0], other_group, "500.00", ["500.00"]),
        ]
        for student, group, price, payments in pairs:
            subscription, _ = Subscription.objects.get_or_create(
                student=student,
                group=group,
                status=Subscription.Status.ACTIVE,
                defaults={"price": Decimal(price), "started_on": today - timedelta(days=30)},
            )
            for amount in payments:
                amount = Decimal(amount)
                if amount <= 0:
                    continue
                Payment.objects.get_or_create(
                    subscription=subscription,
                    amount=amount,
                    defaults={
                        "method": Payment.Method.CASH,
                        "paid_on": today - timedelta(days=10),
                        "recorded_by": group.teacher,
                    },
                )

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write("")
        self.stdout.write(f"Demo logins (password for all: {DEMO_PASSWORD})")
        self.stdout.write("  admin   admin@nasaq.test   -> sees every centre")
        self.stdout.write("  teacher mona@nasaq.test    -> Nasaq Demo Centre only")
        self.stdout.write("  teacher nadia@nasaq.test   -> Second Demo Centre only")
        self.stdout.write("")
        self.stdout.write(
            "Students, groups, sessions, attendance, subscriptions and payments "
            "were created for both centres."
        )

    def _user(self, email: str, full_name: str, role: str, centre: Centre) -> User:
        user, created = User.objects.get_or_create(
            email=email,
            defaults={"full_name": full_name, "role": role, "centre": centre},
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password"])
        return user

    def _student(self, centre: Centre, name: str, grade: str, guardian: str, phone: str) -> Student:
        student, _ = Student.objects.get_or_create(
            centre=centre,
            full_name=name,
            defaults={"grade": grade, "guardian_name": guardian, "guardian_phone": phone},
        )
        return student

    def _group(self, centre, teacher, name, subject, level, fee) -> Group:
        group, _ = Group.objects.get_or_create(
            centre=centre,
            name=name,
            defaults={
                "teacher": teacher,
                "subject": subject,
                "level": level,
                "monthly_fee": Decimal(fee),
            },
        )
        return group

    def _session(self, group: Group, day: date, start: time, topic: str) -> Session:
        session, _ = Session.objects.get_or_create(
            group=group,
            date=day,
            start_time=start,
            defaults={"topic": topic, "duration_minutes": 90},
        )
        return session
