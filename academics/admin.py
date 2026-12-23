from django.contrib import admin

from academics.models import Attendance, Group, Session, Student


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ["full_name", "centre", "grade", "is_active"]
    list_filter = ["centre", "is_active"]
    search_fields = ["full_name", "guardian_name", "guardian_phone"]


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ["name", "subject", "teacher", "centre", "monthly_fee", "is_active"]
    list_filter = ["centre", "is_active", "subject"]
    search_fields = ["name", "subject"]


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ["group", "date", "start_time", "status"]
    list_filter = ["status", "date"]
    search_fields = ["group__name", "topic"]


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ["session", "student", "status"]
    list_filter = ["status"]
    search_fields = ["student__full_name"]
