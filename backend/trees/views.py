"""路樹與主檔 API（掛在 /api/trees/）。端點與 docs/frontend-api.md §3、§4 一致。"""

from django.db import IntegrityError, transaction
from django.db.models import CharField, Q
from django.db.models.functions import Cast
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import IsAdminForWrites, StandardPagination, get_or_404, is_admin

from . import selectors, services
from .models import SpeciesTrait, Tree
from .serializers import SpeciesTraitSerializer, TreeSerializer, ZipcodeSerializer


# ---------------------------------------------------------------- 主檔（下拉選單用，唯讀）

class ZipcodeListView(generics.ListAPIView):
    """GET ?borough=：Zipcode[]，含 tree_count（該區使用中的路樹數）。"""

    serializer_class = ZipcodeSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = selectors.zipcodes_with_count()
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


class TreeListCreateView(APIView):
    """GET 查詢路樹（分頁，公開）；POST 新增路樹（管理員）。"""

    permission_classes = [IsAdminForWrites]

    def get(self, request):
        params = request.query_params
        queryset = selectors.trees_with_stats()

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

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset.order_by("tree_id"), request, view=self)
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
