"""Filter sets that make the payment and subscription lists useful."""

from django_filters import rest_framework as filters

from billing.models import Payment, Subscription


class PaymentFilter(filters.FilterSet):
    paid_on = filters.DateFromToRangeFilter()
    paid_after = filters.DateFilter(field_name="paid_on", lookup_expr="gte")
    paid_before = filters.DateFilter(field_name="paid_on", lookup_expr="lte")
    student = filters.NumberFilter(field_name="subscription__student_id")
    group = filters.NumberFilter(field_name="subscription__group_id")
    min_amount = filters.NumberFilter(field_name="amount", lookup_expr="gte")

    class Meta:
        model = Payment
        fields = ["method", "subscription"]


class SubscriptionFilter(filters.FilterSet):
    started_after = filters.DateFilter(field_name="started_on", lookup_expr="gte")
    started_before = filters.DateFilter(field_name="started_on", lookup_expr="lte")

    class Meta:
        model = Subscription
        fields = ["status", "group", "student"]
