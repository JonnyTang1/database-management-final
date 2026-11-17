from django.db import transaction
from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework import permissions, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import District, Inspection, MaintenanceTask, Road, Species, Tree
from .serializers import (
    DistrictSerializer,
    InspectionSerializer,
    MaintenanceTaskSerializer,
    RoadSerializer,
    SpeciesSerializer,
    TreeSerializer,
)

OPEN_TASK_STATUSES = [MaintenanceTask.Status.PENDING, MaintenanceTask.Status.IN_PROGRESS]


class IsStaffOrReadOnly(permissions.BasePermission):
    """基本資料（行政區、路段、樹種）：登入者可讀，只有管理員可新增 / 修改 / 刪除。"""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.method in permissions.SAFE_METHODS or request.user.is_staff


class DeleteRequiresStaff(permissions.BasePermission):
    """業務資料：登入者可新增 / 修改，刪除限管理員。"""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.method != "DELETE" or request.user.is_staff


def _param(request, name):
    value = request.query_params.get(name, "").strip()
    return value or None


class DistrictViewSet(viewsets.ModelViewSet):
    serializer_class = DistrictSerializer
    permission_classes = [IsStaffOrReadOnly]
    pagination_class = None

    def get_queryset(self):
        return District.objects.annotate(road_count=Count("roads"))


class RoadViewSet(viewsets.ModelViewSet):
    serializer_class = RoadSerializer
    permission_classes = [IsStaffOrReadOnly]
    pagination_class = None

    def get_queryset(self):
        qs = Road.objects.select_related("district").annotate(tree_count=Count("trees"))
        if district := _param(self.request, "district"):
            qs = qs.filter(district_id=district)
        return qs


class SpeciesViewSet(viewsets.ModelViewSet):
    serializer_class = SpeciesSerializer
    permission_classes = [IsStaffOrReadOnly]
    pagination_class = None

    def get_queryset(self):
        return Species.objects.annotate(tree_count=Count("trees"))


class TreeViewSet(viewsets.ModelViewSet):
    """
    GET /api/trees/trees/?q=&district=&road=&species=&health=&status=
    """

    serializer_class = TreeSerializer
    permission_classes = [DeleteRequiresStaff]

    def get_queryset(self):
        qs = Tree.objects.select_related("species", "road__district").annotate(
            last_inspected_on=Max("inspections__inspected_on"),
            open_task_count=Count("tasks", filter=Q(tasks__status__in=OPEN_TASK_STATUSES), distinct=True),
        )
        p = lambda name: _param(self.request, name)  # noqa: E731
        if q := p("q"):
            qs = qs.filter(Q(code__icontains=q) | Q(road__name__icontains=q) | Q(species__common_name__icontains=q))
        if v := p("district"):
            qs = qs.filter(road__district_id=v)
        if v := p("road"):
            qs = qs.filter(road_id=v)
        if v := p("species"):
            qs = qs.filter(species_id=v)
        if v := p("health"):
            qs = qs.filter(health=v)
        if v := p("status"):
            qs = qs.filter(status=v)
        return qs


class InspectionViewSet(viewsets.ModelViewSet):
    """GET /api/trees/inspections/?tree= ；新增巡查時同步更新該路樹的健康狀態。"""

    serializer_class = InspectionSerializer
    permission_classes = [DeleteRequiresStaff]

    def get_queryset(self):
        qs = Inspection.objects.select_related("tree", "inspector")
        if v := _param(self.request, "tree"):
            qs = qs.filter(tree_id=v)
        if v := _param(self.request, "health"):
            qs = qs.filter(health=v)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        inspection = serializer.save(inspector=self.request.user)
        tree = inspection.tree
        # 只有最新一筆巡查會覆寫路樹的健康狀態（補登舊紀錄不影響）
        latest = tree.inspections.order_by("-inspected_on", "-id").first()
        if latest and latest.pk == inspection.pk:
            tree.health = inspection.health
            tree.save(update_fields=["health", "updated_at"])


class MaintenanceTaskViewSet(viewsets.ModelViewSet):
    """GET /api/trees/tasks/?tree=&status=&kind=&open=1"""

    serializer_class = MaintenanceTaskSerializer
    permission_classes = [DeleteRequiresStaff]

    def get_queryset(self):
        qs = MaintenanceTask.objects.select_related("tree__road", "assignee")
        p = lambda name: _param(self.request, name)  # noqa: E731
        if v := p("tree"):
            qs = qs.filter(tree_id=v)
        if v := p("status"):
            qs = qs.filter(status=v)
        if v := p("kind"):
            qs = qs.filter(kind=v)
        if p("open") == "1":
            qs = qs.filter(status__in=OPEN_TASK_STATUSES)
        return qs

    @transaction.atomic
    def perform_update(self, serializer):
        task = serializer.save()
        # 移除工單完成後，路樹標記為已移除
        if task.kind == MaintenanceTask.Kind.REMOVAL and task.status == MaintenanceTask.Status.DONE:
            Tree.objects.filter(pk=task.tree_id).update(status=Tree.Status.REMOVED, updated_at=timezone.now())


class DashboardView(APIView):
    """GET /api/trees/dashboard/：首頁統計。"""

    def get(self, request):
        today = timezone.localdate()
        active = Tree.objects.filter(status=Tree.Status.ACTIVE)
        health_counts = {row["health"]: row["n"] for row in active.values("health").annotate(n=Count("id"))}
        task_counts = {
            row["status"]: row["n"] for row in MaintenanceTask.objects.values("status").annotate(n=Count("id"))
        }
        overdue = MaintenanceTask.objects.filter(status__in=OPEN_TASK_STATUSES, scheduled_on__lt=today)
        recent = Inspection.objects.select_related("tree", "inspector")[:10]
        return Response(
            {
                "tree_total": active.count(),
                "removed_total": Tree.objects.filter(status=Tree.Status.REMOVED).count(),
                "health": [
                    {"value": value, "label": label, "count": health_counts.get(value, 0)}
                    for value, label in Tree.Health.choices
                ],
                "tasks": [
                    {"value": value, "label": label, "count": task_counts.get(value, 0)}
                    for value, label in MaintenanceTask.Status.choices
                ],
                "overdue_task_count": overdue.count(),
                "recent_inspections": InspectionSerializer(recent, many=True).data,
            }
        )


class OptionsView(APIView):
    """GET /api/trees/options/：前端下拉選單用的選項（choices）。"""

    def get(self, request):
        def opts(choices):
            return [{"value": v, "label": label} for v, label in choices]

        return Response(
            {
                "tree_health": opts(Tree.Health.choices),
                "tree_status": opts(Tree.Status.choices),
                "task_kind": opts(MaintenanceTask.Kind.choices),
                "task_priority": opts(MaintenanceTask.Priority.choices),
                "task_status": opts(MaintenanceTask.Status.choices),
            }
        )
