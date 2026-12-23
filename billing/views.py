"""Viewsets for subscriptions and payments."""

from decimal import Decimal

from django.db.models import DecimalField, Sum, Value
from django.db.models.functions import Coalesce
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from billing.filters import PaymentFilter, SubscriptionFilter
from billing.models import Payment, Subscription
from billing.serializers import PaymentSerializer, SubscriptionSerializer
from core.caching import CachedListMixin
from core.mixins import CentreScopedQuerysetMixin
from core.permissions import IsSameCentre


class SubscriptionViewSet(CachedListMixin, CentreScopedQuerysetMixin, viewsets.ModelViewSet):
    """What each student owes, with the paid total and the remaining balance."""

    cache_scope = "subscription"
    # The paid total is summed in the query, not per row in the serializer.
    queryset = Subscription.objects.select_related("student", "group").annotate(
        paid_total=Coalesce(
            Sum("payments__amount"),
            Value(Decimal("0.00")),
            output_field=DecimalField(max_digits=10, decimal_places=2),
        )
    )
    serializer_class = SubscriptionSerializer
    permission_classes = [IsAuthenticated, IsSameCentre]
    centre_lookup = "student__centre"
    filterset_class = SubscriptionFilter
    search_fields = ["student__full_name", "group__name"]
    ordering_fields = ["started_on", "price", "created_at"]
    ordering = ["-started_on"]


class PaymentViewSet(CachedListMixin, CentreScopedQuerysetMixin, viewsets.ModelViewSet):
    """Payments received against a subscription."""

    cache_scope = "payment"
    queryset = Payment.objects.select_related(
        "subscription", "subscription__student", "subscription__group"
    )
    serializer_class = PaymentSerializer
    permission_classes = [IsAuthenticated, IsSameCentre]
    centre_lookup = "subscription__student__centre"
    filterset_class = PaymentFilter
    search_fields = ["reference", "subscription__student__full_name", "subscription__group__name"]
    ordering_fields = ["paid_on", "amount", "created_at"]
    ordering = ["-paid_on", "-created_at"]
