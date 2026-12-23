"""Viewsets for students, groups, sessions and attendance."""

from django.db.models import Count
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from academics.models import Attendance, Group, Session, Student
from academics.serializers import (
    AttendanceSerializer,
    GroupSerializer,
    SessionSerializer,
    StudentSerializer,
)
from core.caching import CachedListMixin
from core.mixins import CentreScopedQuerysetMixin
from core.permissions import IsSameCentre


class StudentViewSet(CachedListMixin, CentreScopedQuerysetMixin, viewsets.ModelViewSet):
    """Students of the signed-in user's centre."""

    cache_scope = "student"
    queryset = Student.objects.all()
    serializer_class = StudentSerializer
    permission_classes = [IsAuthenticated, IsSameCentre]
    filterset_fields = ["is_active", "grade"]
    search_fields = ["full_name", "guardian_name", "guardian_phone"]
    ordering_fields = ["full_name", "created_at", "grade"]
    ordering = ["full_name"]

    def perform_create(self, serializer):
        serializer.save(centre=self.request.user.centre)


class GroupViewSet(CachedListMixin, CentreScopedQuerysetMixin, viewsets.ModelViewSet):
    """Teaching groups, with the teacher and the student count."""

    cache_scope = "group"
    queryset = Group.objects.select_related("teacher").annotate(
        student_count=Count("subscriptions", distinct=True)
    )
    serializer_class = GroupSerializer
    permission_classes = [IsAuthenticated, IsSameCentre]
    filterset_fields = ["is_active", "subject", "teacher"]
    search_fields = ["name", "subject", "teacher__full_name"]
    ordering_fields = ["name", "monthly_fee", "created_at"]
    ordering = ["name"]

    def perform_create(self, serializer):
        serializer.save(centre=self.request.user.centre)


class SessionViewSet(CentreScopedQuerysetMixin, viewsets.ModelViewSet):
    """Sittings of a group, and the attendance recorded for each one."""

    queryset = Session.objects.select_related("group").annotate(
        attendance_count=Count("attendance", distinct=True)
    )
    serializer_class = SessionSerializer
    permission_classes = [IsAuthenticated, IsSameCentre]
    centre_lookup = "group__centre"
    filterset_fields = ["status", "group", "date"]
    search_fields = ["topic", "group__name"]
    ordering_fields = ["date", "start_time", "created_at"]
    ordering = ["-date", "start_time"]

    @action(detail=True, methods=["get"], url_path="attendance")
    def attendance(self, request, pk=None):
        session = self.get_object()
        records = Attendance.objects.filter(session=session).select_related("student")
        page = self.paginate_queryset(records)
        serializer = AttendanceSerializer(page, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data)


class AttendanceViewSet(CentreScopedQuerysetMixin, viewsets.ModelViewSet):
    """Attendance rows. One student, one session, one record."""

    queryset = Attendance.objects.select_related("student", "session", "session__group")
    serializer_class = AttendanceSerializer
    permission_classes = [IsAuthenticated, IsSameCentre]
    centre_lookup = "session__group__centre"
    filterset_fields = ["status", "session", "student"]
    search_fields = ["student__full_name", "note"]
    ordering_fields = ["created_at", "student__full_name"]
    ordering = ["-created_at"]
