from django.contrib import admin

from billing.models import Payment, Subscription


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ["student", "group", "price", "status", "started_on"]
    list_filter = ["status", "group"]
    search_fields = ["student__full_name", "group__name"]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["subscription", "amount", "method", "paid_on"]
    list_filter = ["method", "paid_on"]
    search_fields = ["reference", "subscription__student__full_name"]
