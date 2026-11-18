from django.urls import path

from .views import SpeciesTraitDetailView, SpeciesTraitListView, ZipcodeDetailView, ZipcodeListView

urlpatterns = [
    path("zipcodes/", ZipcodeListView.as_view(), name="zipcode-list"),
    path("zipcodes/<str:pk>/", ZipcodeDetailView.as_view(), name="zipcode-detail"),
    path("species/", SpeciesTraitListView.as_view(), name="species-list"),
    path("species/<path:pk>/", SpeciesTraitDetailView.as_view(), name="species-detail"),
]
