"""The dashboard summary: the expensive read path that is worth caching."""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from academics.models import Attendance, Group, Session, Student
from accounts.models import Role
from billing.models import Payment, Subscription
from core.cache import scoped_key


def scoped_centre(user):
    """Same rule as the viewsets: admins see everything, teachers their centre."""
    if user.is_superuser or user.role == Role.ADMIN or user.centre_id is None:
        return None
    return user.centre_id


def build_summary(centre_id):
    today = timezone.localdate()
    since = today - timedelta(days=30)

    students = Student.objects.all()
    groups = Group.objects.all()
    sessions = Session.objects.all()
    attendance = Attendance.objects.all()
    payments = Payment.objects.all()
    subscriptions = Subscription.objects.all()
    if centre_id is not None:
        students = students.filter(centre_id=centre_id)
        groups = groups.filter(centre_id=centre_id)
        sessions = sessions.filter(group__centre_id=centre_id)
        attendance = attendance.filter(session__group__centre_id=centre_id)
        payments = payments.filter(subscription__student__centre_id=centre_id)
        subscriptions = subscriptions.filter(student__centre_id=centre_id)

    attendance_totals = attendance.filter(session__date__gte=since).aggregate(
        total=Count("id"),
        attended=Count("id", filter=Q(status__in=["present", "late"])),
    )
    total = attendance_totals["total"] or 0
    attended = attendance_totals["attended"] or 0

    billable = subscriptions.filter(
        status__in=[Subscription.Status.ACTIVE, Subscription.Status.OVERDUE]
    ).annotate(
        paid=Coalesce(
            Sum("payments__amount"),
            Value(Decimal("0.00")),
            output_field=DecimalField(max_digits=10, decimal_places=2),
        )
    )
    outstanding = sum((row.price - row.paid for row in billable), Decimal("0.00"))
    overdue = sum(1 for row in billable if row.status == Subscription.Status.OVERDUE)

    payment_totals = payments.filter(paid_on__gte=since).aggregate(
        count=Count("id"),
        amount=Coalesce(
            Sum("amount"),
            Value(Decimal("0.00")),
            output_field=DecimalField(max_digits=10, decimal_places=2),
        ),
    )

    return {
        "students_active": students.filter(is_active=True).count(),
        "groups_active": groups.filter(is_active=True).count(),
        "sessions_next_7_days": sessions.filter(
            date__gte=today, date__lte=today + timedelta(days=7)
        ).count(),
        "attendance_rate_last_30_days": round(attended / total, 3) if total else None,
        "outstanding_balance": str(outstanding.quantize(Decimal("0.01"))),
        "overdue_subscriptions": overdue,
        "payments_last_30_days": payment_totals["count"] or 0,
        "payments_last_30_days_total": str(payment_totals["amount"]),
    }


@extend_schema(responses={200: dict}, tags=["reports"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def centre_summary(request):
    """Aggregates for the centre dashboard, cached for CACHE_TTL_SECONDS."""
    centre_id = scoped_centre(request.user)
    key = scoped_key("reports", centre_id or "all", "summary")
    cached = cache.get(key)
    if cached is not None:
        return Response(cached)
    summary = build_summary(centre_id)
    cache.set(key, summary, settings.CACHE_TTL_SECONDS)
    return Response(summary)
