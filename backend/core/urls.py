from django.urls import path

from .dashboard import DashboardView
from .uploads import UploadView
from .views import CsrfView, HealthView, LoginView, LogoutView, MeView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("uploads/", UploadView.as_view(), name="upload"),
]
