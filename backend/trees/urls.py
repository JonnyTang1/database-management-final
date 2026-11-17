from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("districts", views.DistrictViewSet, basename="district")
router.register("roads", views.RoadViewSet, basename="road")
router.register("species", views.SpeciesViewSet, basename="species")
router.register("trees", views.TreeViewSet, basename="tree")
router.register("inspections", views.InspectionViewSet, basename="inspection")
router.register("tasks", views.MaintenanceTaskViewSet, basename="task")

urlpatterns = [
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("options/", views.OptionsView.as_view(), name="options"),
    path("", include(router.urls)),
]
