"""路樹與主檔 API（掛在 /api/trees/）。端點與 docs/frontend-api.md §3、§4 一致。"""

from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import CharField, Q
from django.db.models.functions import Cast
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import IsAdminForWrites, StandardPagination, get_or_404, int_param, is_admin
from core.behavior import log_event

from . import selectors, services
from .models import SpeciesTrait, Tree
from .serializers import (
    SpeciesTraitSerializer, TreeMapSerializer, TreeSerializer, ZipcodeGeoSerializer, ZipcodeSerializer,
)


# ---------------------------------------------------------------- 主檔（下拉選單用，唯讀）

class ZipcodeListView(generics.ListAPIView):
    """GET ?borough=&geo=true：Zipcode[]，含 tree_count（該區使用中的路樹數）。

    geo=true 時另附 center_lat / center_lng（該區使用中路樹座標的平均值）。
    """

    permission_classes = [AllowAny]

    def _geo(self):
        return self.request.query_params.get("geo", "").lower() == "true"

    def get_serializer_class(self):
        return ZipcodeGeoSerializer if self._geo() else ZipcodeSerializer

    def get_queryset(self):
        queryset = selectors.zipcodes_with_count(geo=self._geo())
        borough = self.request.query_params.get("borough", "").strip()
        return queryset.filter(borough__iexact=borough) if borough else queryset


class ZipcodeDetailView(generics.RetrieveAPIView):
    serializer_class = ZipcodeSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return selectors.zipcodes_with_count()


class SpeciesTraitListView(generics.ListAPIView):
    serializer_class = SpeciesTraitSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = SpeciesTrait.objects.all()
        search = self.request.query_params.get("search", "").strip()
        return queryset.filter(spc_common__icontains=search) if search else queryset


class SpeciesTraitDetailView(generics.RetrieveAPIView):
    queryset = SpeciesTrait.objects.all()
    serializer_class = SpeciesTraitSerializer
    permission_classes = [AllowAny]


# ---------------------------------------------------------------- 路樹

def _bool_param(request, name):
    value = request.query_params.get(name)
    if value in (None, ""):
        return None
    if value.lower() not in ("true", "false"):
        raise ValidationError({name: "請使用 true 或 false。"})
    return value.lower() == "true"


def _tree_data(tree_id):
    return TreeSerializer(selectors.trees_with_stats().get(pk=tree_id)).data


def _bbox_param(request):
    """bbox=south,west,north,east（緯度,經度,緯度,經度）；未提供時回傳 None。"""
    value = request.query_params.get("bbox", "").strip()
    if not value:
        return None
    try:
        south, west, north, east = (Decimal(part) for part in value.split(","))
    except (InvalidOperation, ValueError):
        raise ValidationError({"bbox": ["格式應為 south,west,north,east。"]}) from None
    if not (-90 <= south <= north <= 90 and -180 <= west <= 180 and -180 <= east <= 180):
        raise ValidationError({"bbox": ["座標超出範圍。"]})
    return south, west, north, east


SEARCH_FILTERS = ("search", "zipcode", "borough", "spc_common", "status", "health", "adoption_open", "adoptable")


def search_filters(request):
    """行為紀錄用：本次查詢使用的篩選條件。"""
    out = {}
    for name in SEARCH_FILTERS:
        value = request.query_params.get(name, "").strip()
        if value:
            out[name] = value.lower() == "true" if name in ("adoption_open", "adoptable") else value
    return out


def filter_trees(request, queryset):
    """路樹列表與地圖共用的篩選條件（見 docs/frontend-api.md §4）。"""
    params = request.query_params

    # is_active 預設 true；false 只看已停用的、all 看全部（僅管理員）
    active = params.get("is_active", "true").lower()
    if active not in ("true", "false", "all"):
        raise ValidationError({"is_active": "請使用 true、false 或 all。"})
    if active != "true" and not is_admin(request.user):
        raise PermissionDenied("只有管理員可以查詢已停用的路樹。")
    if active != "all":
        queryset = queryset.filter(is_active=(active == "true"))

    for param, field in (
        ("zipcode", "zipcode_id"), ("borough", "zipcode__borough__iexact"), ("spc_common", "species_id"),
        ("status", "status"), ("health", "health"),
    ):
        value = params.get(param, "")
        if value:
            queryset = queryset.filter(**{field: value})
    adoption_open = _bool_param(request, "adoption_open")
    if adoption_open is not None:
        queryset = queryset.filter(adoption_open=adoption_open)
    if _bool_param(request, "adoptable"):
        queryset = queryset.filter(selectors.adoptable_filter())

    search = params.get("search", "").strip()
    if search:
        queryset = queryset.annotate(tree_id_text=Cast("tree_id", CharField())).filter(
            Q(tree_id_text__icontains=search)
            | Q(address__icontains=search)
            | Q(species__spc_common__icontains=search)
            | Q(zipcode__zipcode__icontains=search)
        )

    bbox = _bbox_param(request)
    if bbox:
        south, west, north, east = bbox
        queryset = queryset.filter(latitude__range=(south, north))
        if west <= east:
            queryset = queryset.filter(longitude__range=(west, east))
        else:  # 跨越換日線
            queryset = queryset.filter(Q(longitude__gte=west) | Q(longitude__lte=east))
    return queryset


class TreeListCreateView(APIView):
    """GET 查詢路樹（分頁，公開）；POST 新增路樹（管理員）。"""

    permission_classes = [IsAdminForWrites]

    def get(self, request):
        queryset = filter_trees(request, selectors.trees_with_stats())

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset.order_by("tree_id"), request, view=self)
        filters = search_filters(request)
        if filters and request.query_params.get("page", "1") == "1":
            log_event(request, "tree_search", filters=filters, result_count=paginator.page.paginator.count,
                      zipcode=filters.get("zipcode"))
        return paginator.get_paginated_response(TreeSerializer(page, many=True).data)

    def post(self, request):
        serializer = TreeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                tree = serializer.save()
        except IntegrityError:
            if Tree.objects.filter(pk=serializer.validated_data["tree_id"]).exists():
                raise ValidationError({"tree_id": ["路樹編號已存在。"]}) from None
            raise
        return Response(_tree_data(tree.pk), status=status.HTTP_201_CREATED)


MAP_DEFAULT_LIMIT = 1000
MAP_MAX_LIMIT = 3000


class TreeMapView(APIView):
    """GET 地圖檢索（公開）：與列表相同的篩選條件，另支援 bbox= 與 limit=，不分頁。

    回傳 {count, truncated, results: MapTree[]}；truncated 表示範圍內的路樹超過 limit。
    """

    permission_classes = [AllowAny]

    def get(self, request):
        limit = int_param(request, "limit") or MAP_DEFAULT_LIMIT
        limit = max(1, min(limit, MAP_MAX_LIMIT))
        queryset = filter_trees(request, selectors.trees_with_stats()).order_by("tree_id")
        rows = list(queryset[: limit + 1])
        truncated = len(rows) > limit
        rows = rows[:limit]
        bbox = _bbox_param(request)
        log_event(request, "map_browse", bbox=[float(v) for v in bbox] if bbox else None,
                  filters=search_filters(request), result_count=len(rows), truncated=truncated,
                  zipcode=request.query_params.get("zipcode", "").strip() or None)
        return Response({"count": len(rows), "truncated": truncated, "results": TreeMapSerializer(rows, many=True).data})


class TreeDetailView(APIView):
    """GET 路樹詳情（含樹種、歷次案件與認養）；PATCH 編輯、DELETE 軟刪除（管理員）。"""

    permission_classes = [IsAdminForWrites]

    def get(self, request, pk):
        from adoptions.selectors import adoptions_with_stats
        from adoptions.serializers import adoption_data
        from tickets.selectors import tickets_queryset
        from tickets.serializers import ticket_data

        queryset = selectors.trees_with_stats()
        if not is_admin(request.user):
            queryset = queryset.filter(is_active=True)
        tree = get_or_404(queryset, "找不到這棵路樹。", pk=pk)

        data = dict(TreeSerializer(tree).data)
        data["species"] = SpeciesTraitSerializer(tree.species).data if tree.species_id else None
        tickets = tickets_queryset().filter(tree=tree).order_by("-created_at", "-ticket_id")
        data["tickets"] = [ticket_data(t, viewer=request.user) for t in tickets]
        adoptions = adoptions_with_stats().filter(application__tree=tree).order_by("-adopted_at", "-application_id")
        data["adoptions"] = [adoption_data(a) for a in adoptions]
        log_event(request, "tree_view", tree_id=tree.tree_id, zipcode=tree.zipcode_id,
                  borough=tree.zipcode.borough, spc_common=tree.species_id)
        return Response(data)

    def patch(self, request, pk):
        # 與軟刪除鎖同一列，避免以舊資料覆寫
        with transaction.atomic():
            tree = get_or_404(Tree.objects.select_for_update(), "找不到這棵路樹。", pk=pk)
            serializer = TreeSerializer(tree, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(_tree_data(pk))

    def delete(self, request, pk):
        tree = services.deactivate_tree(pk)
        return Response({"detail": f"路樹 #{tree.tree_id} 已標示為停用"})


class TreeRestoreView(APIView):
    permission_classes = [IsAdminForWrites]

    def post(self, request, pk):
        services.restore_tree(pk)
        return Response(_tree_data(pk))


class TreeDeactivateView(APIView):
    """POST：與 DELETE 相同（保留給不方便送 DELETE 的用戶端）。"""

    permission_classes = [IsAdminForWrites]

    def post(self, request, pk):
        services.deactivate_tree(pk)
        return Response(_tree_data(pk))
