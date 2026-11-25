from django.urls import path

from .views import MyAreaView, WorkerAreaUnlockView, WorkerAreaView, WorkerDetailView, WorkerListView

# 掛在 /api/accounts/
urlpatterns = [
    path("workers/", WorkerListView.as_view(), name="worker-list"),
    path("workers/<int:user_id>/", WorkerDetailView.as_view(), name="worker-detail"),
    path("workers/<int:user_id>/area/", WorkerAreaView.as_view(), name="worker-area"),
    path("workers/<int:user_id>/area/unlock/", WorkerAreaUnlockView.as_view(), name="worker-area-unlock"),
    path("me/area/", MyAreaView.as_view(), name="my-area"),
]
