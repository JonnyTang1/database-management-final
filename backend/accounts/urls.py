from django.urls import path

from .user_views import MyPasswordView, MyProfileView, UserDetailView, UserListCreateView, UserPasswordResetView
from .views import MyAreaView, WorkerAreaUnlockView, WorkerAreaView, WorkerDetailView, WorkerListView

# 掛在 /api/accounts/
urlpatterns = [
    path("workers/", WorkerListView.as_view(), name="worker-list"),
    path("workers/<int:user_id>/", WorkerDetailView.as_view(), name="worker-detail"),
    path("workers/<int:user_id>/area/", WorkerAreaView.as_view(), name="worker-area"),
    path("workers/<int:user_id>/area/unlock/", WorkerAreaUnlockView.as_view(), name="worker-area-unlock"),
    path("me/area/", MyAreaView.as_view(), name="my-area"),
    path("me/", MyProfileView.as_view(), name="my-profile"),
    path("me/password/", MyPasswordView.as_view(), name="my-password"),
    path("users/", UserListCreateView.as_view(), name="user-list"),
    path("users/<int:user_id>/", UserDetailView.as_view(), name="user-detail"),
    path("users/<int:user_id>/password/", UserPasswordResetView.as_view(), name="user-password-reset"),
]
