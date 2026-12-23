"""Subscriptions and the payments made against them."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from academics.models import Group, Student
from accounts.models import User


class Subscription(models.Model):
    """What a student owes for a group over a period."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        OVERDUE = "overdue", "Overdue"
        PAUSED = "paused", "Paused"
        CANCELLED = "cancelled", "Cancelled"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="subscriptions")
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="subscriptions")
    started_on = models.DateField(default=timezone.localdate)
    ends_on = models.DateField(null=True, blank=True)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    last_reminder_at = models.DateTimeField(
        null=True, blank=True, help_text="When the payment reminder last went out."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-started_on"]
        constraints = [
            models.CheckConstraint(check=models.Q(price__gt=0), name="subscription_price_positive"),
            models.UniqueConstraint(
                fields=["student", "group"],
                condition=models.Q(status="active"),
                name="unique_active_subscription",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.student.full_name} - {self.group.name}"

    def clean(self):
        if self.student_id and self.group_id and self.student.centre_id != self.group.centre_id:
            raise ValidationError({"student": "Student and group belong to different centres."})
        if self.ends_on and self.started_on and self.ends_on < self.started_on:
            raise ValidationError({"ends_on": "The end date cannot be before the start date."})

    @property
    def centre_id(self):
        return self.student.centre_id

    def total_paid(self, exclude_payment=None) -> Decimal:
        payments = self.payments.all()
        if exclude_payment is not None and exclude_payment.pk:
            payments = payments.exclude(pk=exclude_payment.pk)
        total = payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        return Decimal(total).quantize(Decimal("0.01"))

    def remaining_balance(self, exclude_payment=None) -> Decimal:
        return (self.price - self.total_paid(exclude_payment)).quantize(Decimal("0.01"))


class Payment(models.Model):
    """Money received against a subscription."""

    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        CARD = "card", "Card"
        TRANSFER = "transfer", "Bank transfer"
        WALLET = "wallet", "Mobile wallet"

    subscription = models.ForeignKey(
        Subscription, on_delete=models.CASCADE, related_name="payments"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.CASH)
    paid_on = models.DateField(default=timezone.localdate)
    reference = models.CharField(max_length=100, blank=True)
    recorded_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-paid_on", "-created_at"]
        constraints = [
            models.CheckConstraint(check=models.Q(amount__gt=0), name="payment_positive")
        ]

    def __str__(self) -> str:
        return f"{self.amount} on {self.subscription_id}"

    @property
    def centre_id(self):
        return self.subscription.student.centre_id

    def clean(self):
        if not self.subscription_id or self.amount is None:
            return
        remaining = self.subscription.remaining_balance(exclude_payment=self)
        if self.amount > remaining:
            raise ValidationError(
                {"amount": f"Payment exceeds the remaining balance of {remaining}."}
            )
