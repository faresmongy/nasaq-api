"""Serializers for subscriptions and payments, with the money rules."""

from decimal import Decimal

from django.db import IntegrityError, transaction
from rest_framework import serializers

from billing.models import Payment, Subscription
from core.serializers import CentreScopedRelationMixin


class SubscriptionSerializer(CentreScopedRelationMixin, serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    group_name = serializers.CharField(source="group.name", read_only=True)
    total_paid = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()

    scoped_relations = {"student": "centre_id", "group": "centre_id"}

    class Meta:
        model = Subscription
        fields = [
            "id",
            "student",
            "student_name",
            "group",
            "group_name",
            "started_on",
            "ends_on",
            "price",
            "status",
            "total_paid",
            "balance",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        validators = []

    def get_total_paid(self, obj) -> str:
        annotated = getattr(obj, "paid_total", None)
        if annotated is None:
            return str(obj.total_paid())
        return str(Decimal(annotated).quantize(Decimal("0.01")))

    def get_balance(self, obj) -> str:
        annotated = getattr(obj, "paid_total", None)
        if annotated is None:
            return str(obj.remaining_balance())
        return str((obj.price - Decimal(annotated)).quantize(Decimal("0.01")))

    def validate(self, attrs):
        student = attrs.get("student") or getattr(self.instance, "student", None)
        group = attrs.get("group") or getattr(self.instance, "group", None)
        price = attrs.get("price", getattr(self.instance, "price", None))
        started_on = attrs.get("started_on", getattr(self.instance, "started_on", None))
        ends_on = attrs.get("ends_on", getattr(self.instance, "ends_on", None))

        if student and group and student.centre_id != group.centre_id:
            raise serializers.ValidationError(
                {"student": "This student and this group belong to different centres."}
            )
        if price is not None and price <= 0:
            raise serializers.ValidationError({"price": "The price must be greater than zero."})
        if started_on and ends_on and ends_on < started_on:
            raise serializers.ValidationError(
                {"ends_on": "The end date cannot be before the start date."}
            )
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return super().create(validated_data)
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {"student": "This student already has an active subscription for this group."}
            ) from exc


class PaymentSerializer(CentreScopedRelationMixin, serializers.ModelSerializer):
    student_name = serializers.CharField(source="subscription.student.full_name", read_only=True)
    group_name = serializers.CharField(source="subscription.group.name", read_only=True)
    subscription_price = serializers.DecimalField(
        source="subscription.price", max_digits=8, decimal_places=2, read_only=True
    )

    scoped_relations = {"subscription": "student__centre_id"}

    class Meta:
        model = Payment
        fields = [
            "id",
            "subscription",
            "student_name",
            "group_name",
            "subscription_price",
            "amount",
            "method",
            "paid_on",
            "reference",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_amount(self, value):
        if value is None or value <= Decimal("0.00"):
            raise serializers.ValidationError("The amount must be greater than zero.")
        return value

    def validate(self, attrs):
        subscription = attrs.get("subscription") or getattr(self.instance, "subscription", None)
        amount = attrs.get("amount") or getattr(self.instance, "amount", None)
        if subscription is None or amount is None:
            return attrs

        if subscription.status == Subscription.Status.CANCELLED:
            raise serializers.ValidationError(
                {"subscription": "This subscription is cancelled; no payment can be recorded."}
            )

        remaining = subscription.remaining_balance(exclude_payment=self.instance)
        if amount > remaining:
            raise serializers.ValidationError(
                {
                    "amount": (
                        f"Payment of {amount} exceeds the remaining balance of "
                        f"{remaining} on this subscription."
                    )
                }
            )
        return attrs

    def _check_balance(self, subscription, amount, exclude=None):
        if subscription.status == Subscription.Status.CANCELLED:
            raise serializers.ValidationError(
                {"subscription": "This subscription is cancelled; no payment can be recorded."}
            )
        remaining = subscription.remaining_balance(exclude_payment=exclude)
        if amount > remaining:
            raise serializers.ValidationError(
                {
                    "amount": (
                        f"Payment of {amount} exceeds the remaining balance of "
                        f"{remaining} on this subscription."
                    )
                }
            )

    def create(self, validated_data):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            validated_data.setdefault("recorded_by", request.user)

        # Two payments submitted at the same moment would both pass the check in
        # validate(); the row lock makes the second one wait, so it sees the
        # first one's effect and is rejected if the balance is now short.
        with transaction.atomic():
            subscription = Subscription.objects.select_for_update().get(
                pk=validated_data["subscription"].pk
            )
            self._check_balance(subscription, validated_data["amount"])
            validated_data["subscription"] = subscription
            return super().create(validated_data)

    def update(self, instance, validated_data):
        subscription = validated_data.get("subscription", instance.subscription)
        amount = validated_data.get("amount", instance.amount)
        with transaction.atomic():
            locked = Subscription.objects.select_for_update().get(pk=subscription.pk)
            self._check_balance(locked, amount, exclude=instance)
            validated_data["subscription"] = locked
            return super().update(instance, validated_data)
