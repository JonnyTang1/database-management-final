from django.urls import path

from .views import (
    AdopterSummaryView, AdoptionDetailView, AdoptionListView, AdoptionReleaseView, ApplicationListCreateView,
    ApplicationReviewView, CareLogListCreateView, CareLogReviewView, MyAdoptionListView, SuspensionListCreateView,
    MySuspensionListView, SuspensionLiftView,
    ViolationListCreateView,
)

# 掛在 /api/adoptions/
urlpatterns = [
    path("applications/", ApplicationListCreateView.as_view(), name="adoption-application-list"),
    path("applications/<int:pk>/review/", ApplicationReviewView.as_view(), name="adoption-application-review"),
    path("mine/", MyAdoptionListView.as_view(), name="adoption-mine"),
    path("care-logs/", CareLogListCreateView.as_view(), name="care-log-list"),
    path("care-logs/<int:pk>/review/", CareLogReviewView.as_view(), name="care-log-review"),
    path("violations/", ViolationListCreateView.as_view(), name="violation-list"),
    path("adopters/", AdopterSummaryView.as_view(), name="adopter-list"),
    path("suspensions/", SuspensionListCreateView.as_view(), name="suspension-list"),
    path("suspensions/mine/", MySuspensionListView.as_view(), name="suspension-mine"),
    path("suspensions/<int:pk>/lift/", SuspensionLiftView.as_view(), name="suspension-lift"),
    path("", AdoptionListView.as_view(), name="adoption-list"),
    path("<int:pk>/", AdoptionDetailView.as_view(), name="adoption-detail"),
    path("<int:pk>/release/", AdoptionReleaseView.as_view(), name="adoption-release"),
]
