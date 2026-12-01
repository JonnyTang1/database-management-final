from django.urls import path

from .views import WishAssignView, WishDetailView, WishListCreateView, WishMapView, WishPlantView, WishReviewView

# 掛在 /api/wishes/
urlpatterns = [
    path("", WishListCreateView.as_view(), name="wish-list"),
    path("map/", WishMapView.as_view(), name="wish-map"),
    path("<int:pk>/", WishDetailView.as_view(), name="wish-detail"),
    path("<int:pk>/review/", WishReviewView.as_view(), name="wish-review"),
    path("<int:pk>/assign/", WishAssignView.as_view(), name="wish-assign"),
    path("<int:pk>/plant/", WishPlantView.as_view(), name="wish-plant"),
]
