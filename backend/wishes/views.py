"""種樹許願 API（掛在 /api/wishes/）。端點與前端 mock 一致。"""

from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import IsBusinessAdmin, IsWorker, flag, get_or_404, is_admin, paginated, status_filter, validated

from . import services
from .models import WishRequest
from .serializers import PlantSerializer, WishAssignSerializer, WishCreateSerializer, WishReviewSerializer, wish_data


def _respond(wish_id, code=status.HTTP_200_OK):
    return Response(wish_data(services.wishes_queryset().get(pk=wish_id)), status=code)


class WishListCreateView(APIView):
    """GET ?mine=true / ?assigned_to_me=true / 管理員看全部，可加 ?status=；POST 提出許願。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        mine, assigned = flag(request, "mine"), flag(request, "assigned_to_me")
        if not mine and not assigned and not is_admin(request.user):
            raise PermissionDenied("只能查詢自己提出的許願。")
        queryset = services.wishes_queryset()
        if mine:
            queryset = queryset.filter(requester=request.user)
        if assigned:
            queryset = queryset.filter(worker=request.user)
        queryset = status_filter(request, queryset, WishRequest.Status.values)
        queryset = queryset.order_by("-created_at", "-wish_id")
        return paginated(request, self, queryset, lambda page: [wish_data(w) for w in page])

    def post(self, request):
        data = validated(WishCreateSerializer, request)
        wish = services.create_wish(user=request.user, **data)
        return _respond(wish.pk, status.HTTP_201_CREATED)


class WishMapView(APIView):
    """GET ?bbox=south,west,north,east：地圖範圍內進行中（審核中 / 核准）的許願。

    供提出許願時避開重複地點；不含提出人等個人資料，只標示是否為自己提出（mine）。
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from trees.views import _bbox_param

        queryset = WishRequest.objects.filter(
            status__in=[WishRequest.Status.SUBMITTED, WishRequest.Status.APPROVED]
        ).order_by("wish_id")
        bbox = _bbox_param(request)
        if bbox:
            south, west, north, east = bbox
            queryset = queryset.filter(lat__range=(south, north), lng__range=(west, east))
        return Response([
            {
                "wish_id": w.wish_id,
                "wished_species": w.wished_species_id,
                "lat": float(w.lat),
                "lng": float(w.lng),
                "status": w.status,
                "mine": w.requester_id == request.user.pk,
            }
            for w in queryset[:1000]
        ])


class WishDetailView(APIView):
    """提出人、負責的維護人員或管理員可查看。"""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        wish = get_or_404(services.wishes_queryset(), "找不到這筆許願。", pk=pk)
        if request.user.pk not in (wish.requester_id, wish.worker_id) and not is_admin(request.user):
            raise PermissionDenied("只能查詢自己提出的許願。")
        return Response(wish_data(wish))


class WishReviewView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, pk):
        data = validated(WishReviewSerializer, request)
        services.review_wish(admin=request.user, wish_id=pk, status=data["status"])
        return _respond(pk)


class WishAssignView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, pk):
        data = validated(WishAssignSerializer, request)
        services.assign_wish(admin=request.user, wish_id=pk, worker_id=data["worker_id"])
        return _respond(pk)


class WishPlantView(APIView):
    permission_classes = [IsAuthenticated, IsWorker]

    def post(self, request, pk):
        data = validated(PlantSerializer, request)
        services.plant_wish(worker=request.user, wish_id=pk, **data)
        return _respond(pk)
