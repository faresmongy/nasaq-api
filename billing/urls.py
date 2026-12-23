from rest_framework.routers import DefaultRouter

from billing.views import PaymentViewSet, SubscriptionViewSet

router = DefaultRouter()
router.register("subscriptions", SubscriptionViewSet, basename="subscription")
router.register("payments", PaymentViewSet, basename="payment")

urlpatterns = router.urls
