"""GET /api/dashboard/：首頁統計，依角色決定哪些區塊有值（見 docs/frontend-api.md §2）。"""

from django.db.models import Exists, OuterRef, Q, Sum
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User, Worker, WorkerArea
from adoptions.models import Adoption, AdoptionApplication, CareLog, Violation
from tickets.models import Assignment, IssueTicket, MaintResult
from tickets.selectors import assignments_queryset, is_open_assignment
from trees.models import Tree
from wishes.models import WishRequest


def _open_assignments(queryset):
    queryset = queryset.filter(ticket__status=IssueTicket.Status.ACCEPTED, ticket__resolved_at__isnull=True)
    return [a for a in assignments_queryset().filter(pk__in=queryset.values("pk")) if is_open_assignment(a)]


def general_stats(user):
    """所有登入者都會回傳（維護人員與管理員同樣可以回報問題、被分派認養樹木的案件）。"""
    my_tickets = IssueTicket.objects.filter(reporter=user)
    my_adoptions = Adoption.objects.filter(application__user=user)
    earned = CareLog.objects.filter(
        adoption__application__user=user, status=CareLog.Status.APPROVED
    ).aggregate(s=Sum("points_earned"))["s"] or 0
    deducted = Violation.objects.filter(adoption__application__user=user).aggregate(s=Sum("points_deducted"))["s"] or 0
    return {
        "my_tickets": my_tickets.count(),
        "my_open_tickets": my_tickets.filter(resolved_at__isnull=True).exclude(
            status__in=[IssueTicket.Status.REJECTED, IssueTicket.Status.CANCELLED]
        ).count(),
        "my_adoptions": my_adoptions.filter(released_at__isnull=True).count(),
        "my_pending_logs": CareLog.objects.filter(
            adoption__application__user=user, status=CareLog.Status.SUBMITTED
        ).count(),
        "my_tasks": len(_open_assignments(Assignment.objects.filter(assignee=user))),
        "my_wishes": WishRequest.objects.filter(requester=user).count(),
        "net_points": earned - deducted,
    }


def worker_stats(user):
    today = timezone.localdate()
    mine = Assignment.objects.filter(assignee=user)
    open_tasks = _open_assignments(mine)
    need_more = 0
    for assignment in assignments_queryset().filter(pk__in=mine.values("pk")):
        results = sorted(assignment.results.all(), key=lambda r: r.result_id)
        if results and results[-1].status == MaintResult.Status.NEED_MORE:
            need_more += 1
    worker = Worker.objects.filter(pk=user.pk).first()
    return {
        "open_tasks": len(open_tasks),
        "overdue_tasks": sum(1 for a in open_tasks if a.due_date < today),
        "need_more_results": need_more,
        "planting_tasks": WishRequest.objects.filter(worker=user, status=WishRequest.Status.APPROVED).count(),
        "area_count": WorkerArea.objects.filter(user_id=user.pk).count(),
        "area_source": worker.area_source if worker else Worker.AreaSource.SELF,
    }


def admin_stats():
    today = timezone.localdate()
    has_assignment = Exists(Assignment.objects.filter(ticket=OuterRef("pk")))
    open_assignments = _open_assignments(Assignment.objects.all())
    return {
        "pending_tickets": IssueTicket.objects.filter(status=IssueTicket.Status.SUBMITTED).count(),
        "unassigned_tickets": IssueTicket.objects.filter(
            Q(status=IssueTicket.Status.ACCEPTED, resolved_at__isnull=True) & ~Q(has_assignment)
        ).count(),
        "pending_results": MaintResult.objects.filter(status=MaintResult.Status.PENDING).exclude(
            assignment__ticket__status=IssueTicket.Status.CANCELLED
        ).count(),
        "pending_applications": AdoptionApplication.objects.filter(
            status=AdoptionApplication.Status.SUBMITTED
        ).count(),
        "pending_logs": CareLog.objects.filter(status=CareLog.Status.SUBMITTED).count(),
        "pending_wishes": WishRequest.objects.filter(status=WishRequest.Status.SUBMITTED).count(),
        "overdue_assignments": sum(1 for a in open_assignments if a.due_date < today),
        "active_adoptions": Adoption.objects.filter(released_at__isnull=True).count(),
        "active_trees": Tree.objects.filter(is_active=True).count(),
    }


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response({
            "general": general_stats(user),
            "worker": worker_stats(user) if user.role == User.Role.WORKER else None,
            "admin": admin_stats() if user.role == User.Role.ADMIN else None,
        })
