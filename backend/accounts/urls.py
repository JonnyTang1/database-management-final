from django.urls import path

from .views import AdminWorkerAreasView, AdminWorkerView, MyWorkerAreasView, MyWorkerView

urlpatterns = [
    path("workers/me/", MyWorkerView.as_view(), name="worker-me"),
    path("workers/me/areas/", MyWorkerAreasView.as_view(), name="worker-me-areas"),
    path("workers/<int:user_id>/", AdminWorkerView.as_view(), name="worker-detail"),
    path("workers/<int:user_id>/areas/", AdminWorkerAreasView.as_view(), name="worker-areas"),
]
