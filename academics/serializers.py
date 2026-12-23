"""Serializers for the academic side of the API."""

from django.db import IntegrityError, transaction
from rest_framework import serializers

from academics.models import Attendance, Group, Session, Student
from accounts.models import Role
from core.serializers import CentreScopedRelationMixin


class StudentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Student
        fields = [
            "id",
            "full_name",
            "guardian_name",
            "guardian_phone",
            "grade",
            "notes",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_full_name(self, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError(
                "A student needs a full name of at least 3 characters."
            )
        return value


class GroupSerializer(CentreScopedRelationMixin, serializers.ModelSerializer):
    teacher_name = serializers.CharField(source="teacher.full_name", read_only=True)
    student_count = serializers.SerializerMethodField()

    scoped_relations = {"teacher": "centre_id"}

    class Meta:
        model = Group
        fields = [
            "id",
            "name",
            "subject",
            "level",
            "teacher",
            "teacher_name",
            "monthly_fee",
            "is_active",
            "student_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_student_count(self, obj) -> int:
        return getattr(obj, "student_count", 0)

    def validate_teacher(self, teacher):
        if teacher.role != Role.TEACHER:
            raise serializers.ValidationError("Groups are taught by teachers only.")
        return teacher

    def validate_monthly_fee(self, value):
        if value < 0:
            raise serializers.ValidationError("The monthly fee cannot be negative.")
        return value


class SessionSerializer(CentreScopedRelationMixin, serializers.ModelSerializer):
    group_name = serializers.CharField(source="group.name", read_only=True)
    attendance_count = serializers.SerializerMethodField()

    scoped_relations = {"group": "centre_id"}

    class Meta:
        model = Session
        fields = [
            "id",
            "group",
            "group_name",
            "date",
            "start_time",
            "duration_minutes",
            "topic",
            "status",
            "attendance_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        validators = []

    def get_attendance_count(self, obj) -> int:
        return getattr(obj, "attendance_count", 0)

    def validate(self, attrs):
        group = attrs.get("group") or getattr(self.instance, "group", None)
        date = attrs.get("date") or getattr(self.instance, "date", None)
        start_time = attrs.get("start_time") or getattr(self.instance, "start_time", None)
        if group and date and start_time:
            clash = Session.objects.filter(group=group, date=date, start_time=start_time)
            if self.instance:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError(
                    {"start_time": "This group already has a session at that time."}
                )
        duration = attrs.get("duration_minutes", getattr(self.instance, "duration_minutes", 90))
        if duration is not None and duration <= 0:
            raise serializers.ValidationError({"duration_minutes": "Must be greater than zero."})
        return attrs


class AttendanceSerializer(CentreScopedRelationMixin, serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    session_label = serializers.CharField(source="__str__", read_only=True)

    scoped_relations = {"session": "group__centre_id", "student": "centre_id"}

    class Meta:
        model = Attendance
        fields = [
            "id",
            "session",
            "session_label",
            "student",
            "student_name",
            "status",
            "note",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        validators = []

    def validate(self, attrs):
        session = attrs.get("session") or getattr(self.instance, "session", None)
        student = attrs.get("student") or getattr(self.instance, "student", None)
        if session and student and student.centre_id != session.group.centre_id:
            raise serializers.ValidationError(
                {"student": "This student belongs to another centre than the session."}
            )
        if session and student:
            duplicate = Attendance.objects.filter(session=session, student=student)
            if self.instance:
                duplicate = duplicate.exclude(pk=self.instance.pk)
            if duplicate.exists():
                raise serializers.ValidationError(
                    {"student": "This student is already recorded for this session."}
                )
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            validated_data.setdefault("recorded_by", request.user)
        try:
            with transaction.atomic():
                return super().create(validated_data)
        except IntegrityError as exc:  # the database constraint is the last word
            raise serializers.ValidationError(
                {"student": "This student is already recorded for this session."}
            ) from exc
