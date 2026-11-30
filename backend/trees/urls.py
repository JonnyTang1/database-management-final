from django.urls import path, re_path

from .views import (
    SpeciesTraitDetailView, SpeciesTraitListView, TreeDeactivateView, TreeDetailView, TreeListCreateView,
    TreeMapView, TreeRestoreView, ZipcodeDetailView, ZipcodeListView,
)

# 掛在 /api/trees/
urlpatterns = [
    path("zipcodes/", ZipcodeListView.as_view(), name="zipcode-list"),
    path("zipcodes/<str:pk>/", ZipcodeDetailView.as_view(), name="zipcode-detail"),
    path("species/", SpeciesTraitListView.as_view(), name="species-list"),
    path("species/<path:pk>/", SpeciesTraitDetailView.as_view(), name="species-detail"),
    path("", TreeListCreateView.as_view(), name="tree-list"),
    path("map/", TreeMapView.as_view(), name="tree-map"),
    re_path(r"^(?P<pk>-?[0-9]+)/$", TreeDetailView.as_view(), name="tree-detail"),
    re_path(r"^(?P<pk>-?[0-9]+)/restore/$", TreeRestoreView.as_view(), name="tree-restore"),
    re_path(r"^(?P<pk>-?[0-9]+)/deactivate/$", TreeDeactivateView.as_view(), name="tree-deactivate"),
]
