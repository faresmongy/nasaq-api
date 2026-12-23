from rest_framework.routers import DefaultRouter

from academics.views import AttendanceViewSet, GroupViewSet, SessionViewSet, StudentViewSet

router = DefaultRouter()
router.register("students", StudentViewSet, basename="student")
router.register("groups", GroupViewSet, basename="group")
router.register("sessions", SessionViewSet, basename="session")
router.register("attendance", AttendanceViewSet, basename="attendance")

urlpatterns = router.urls
