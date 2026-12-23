"""URL layout for the whole API."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from accounts.views import TeacherViewSet
from core.reports import centre_summary
from core.views import health

api_router = DefaultRouter()
api_router.register("teachers", TeacherViewSet, basename="teacher")

urlpatterns = [
    # The bare domain is the link people are given, so send it to the docs.
    path("", RedirectView.as_view(url="/api/docs/", permanent=False), name="root"),
    path("admin/", admin.site.urls),
    path("api/auth/", include("accounts.urls")),
    path("api/", include("academics.urls")),
    path("api/", include("billing.urls")),
    path("api/", include(api_router.urls)),
    path("api/reports/summary/", centre_summary, name="centre-summary"),
    path("api/health/", health, name="health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
