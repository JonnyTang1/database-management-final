"""GET /api/dashboard/：首頁統計，依角色決定哪些區塊有值（見 docs/frontend-api.md §2）。"""

from django.db.models import Exists, OuterRef, Q, Subquery, Sum
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User, Worker, WorkerArea
from adoptions.models import Adoption, AdoptionApplication, CareLog, Violation
from tickets.models import Assignment, IssueTicket, MaintResult
from tickets.selectors import open_assignment_stats
from trees.models import Tree
from wishes.models import WishRequest


def _latest_result_status():
    return Subquery(
        MaintResult.objects.filter(assignment=OuterRef("pk")).order_by("-result_id").values("status")[:1]
    )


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
        "my_tasks": open_assignment_stats(timezone.localdate(), [user.pk]).get(user.pk, (0, 0))[0],
        "my_wishes": WishRequest.objects.filter(requester=user).count(),
        "net_points": earned - deducted,
    }


def worker_stats(user):
    today = timezone.localdate()
    open_tasks, overdue_tasks = open_assignment_stats(today, [user.pk]).get(user.pk, (0, 0))
    need_more = (
        Assignment.objects.filter(assignee=user)
        .annotate(latest_status=_latest_result_status())
        .filter(latest_status=MaintResult.Status.NEED_MORE)
        .count()
    )
    worker = Worker.objects.filter(pk=user.pk).first()
    return {
        "open_tasks": open_tasks,
        "overdue_tasks": overdue_tasks,
        "need_more_results": need_more,
        "planting_tasks": WishRequest.objects.filter(worker=user, status=WishRequest.Status.APPROVED).count(),
        "area_count": WorkerArea.objects.filter(user_id=user.pk).count(),
        "area_source": worker.area_source if worker else Worker.AreaSource.SELF,
    }


def admin_stats():
    today = timezone.localdate()
    has_assignment = Exists(Assignment.objects.filter(ticket=OuterRef("pk")))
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
        "overdue_assignments": sum(overdue for _, overdue in open_assignment_stats(today).values()),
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
