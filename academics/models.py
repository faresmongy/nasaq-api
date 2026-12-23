"""Students, teaching groups, sessions and attendance."""

from django.core.exceptions import ValidationError
from django.db import models

from accounts.models import Centre, Role, User


class Student(models.Model):
    centre = models.ForeignKey(Centre, on_delete=models.CASCADE, related_name="students")
    full_name = models.CharField(max_length=150)
    guardian_name = models.CharField(max_length=150, blank=True)
    guardian_phone = models.CharField(max_length=32, blank=True)
    grade = models.CharField(max_length=32, blank=True, help_text="e.g. Grade 11, Secondary 2")
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]
        indexes = [models.Index(fields=["centre", "full_name"], name="student_centre_name_idx")]

    def __str__(self) -> str:
        return self.full_name


class Group(models.Model):
    """A teaching group: one teacher, one subject, one monthly fee."""

    centre = models.ForeignKey(Centre, on_delete=models.CASCADE, related_name="groups")
    teacher = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="taught_groups",
        limit_choices_to={"role": Role.TEACHER},
    )
    name = models.CharField(max_length=120)
    subject = models.CharField(max_length=80)
    level = models.CharField(max_length=80, blank=True)
    monthly_fee = models.DecimalField(max_digits=8, decimal_places=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                check=models.Q(monthly_fee__gte=0), name="group_fee_not_negative"
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.subject})"

    def clean(self):
        if self.teacher_id and self.teacher.role != Role.TEACHER:
            raise ValidationError({"teacher": "A group must be taught by a teacher."})
        if self.teacher_id and self.teacher.centre_id != self.centre_id:
            raise ValidationError({"teacher": "The teacher belongs to another centre."})


class Session(models.Model):
    """One sitting of a group on a date and time."""

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        HELD = "held", "Held"
        CANCELLED = "cancelled", "Cancelled"

    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="sessions")
    date = models.DateField()
    start_time = models.TimeField()
    duration_minutes = models.PositiveSmallIntegerField(default=90)
    topic = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "date", "start_time"], name="unique_session_slot"
            )
        ]

    def __str__(self) -> str:
        return f"{self.group.name} on {self.date} {self.start_time:%H:%M}"

    @property
    def centre_id(self):
        return self.group.centre_id


class Attendance(models.Model):
    """One student's outcome for one session. At most one row per pair."""

    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        EXCUSED = "excused", "Excused"

    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="attendance")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PRESENT)
    note = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["session__date", "student__full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "student"], name="unique_attendance_per_session"
            )
        ]

    def __str__(self) -> str:
        return f"{self.student.full_name} in {self.session_id}: {self.status}"

    def clean(self):
        if self.student_id and self.session_id:
            if self.student.centre_id != self.session.group.centre_id:
                raise ValidationError(
                    {"student": "This student belongs to another centre than the session."}
                )

    @property
    def centre_id(self):
        return self.session.group.centre_id
