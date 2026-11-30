"""問題案件 / 分派 / 維護結果 API（掛在 /api/tickets/）。端點與 docs/frontend-api.md §5、§6 一致。"""

from django.db.models import CharField, Exists, OuterRef, Q
from django.db.models.functions import Cast
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Worker
from accounts.serializers import user_brief, worker_list_data
from core.api import (
    IsBusinessAdmin, flag, get_or_404, int_param, is_admin, paginated, status_filter, validated,
)

from . import selectors, services
from .models import Assignment, IssueTicket, MaintResult
from .serializers import (
    AssignmentCreateSerializer, ResultCreateSerializer, ResultReviewSerializer, ScheduledCreateSerializer,
    TicketCancelSerializer,
    TicketCreateSerializer, TicketReviewSerializer, assignment_task_data, result_review_data, ticket_data,
)

STAGES = ("pending", "unassigned", "in_progress", "resolved", "cancelled")


def _ticket_response(ticket_id, viewer, code=status.HTTP_200_OK):
    return Response(ticket_data(selectors.tickets_queryset().get(pk=ticket_id), viewer=viewer), status=code)


# ---------------------------------------------------------------- 案件

class TicketListCreateView(APIView):
    """GET ?mine=&status=&ticket_type=&stage=&tree_id=&search=（非管理員須帶 mine=true）；POST 新增問題回報。

    POST 不需登入：未登入者的回報一律為匿名（reporter_id = NULL），無法查詢後續進度。
    """

    def get_permissions(self):
        return [AllowAny()] if self.request.method == "POST" else [IsAuthenticated()]

    def get(self, request):
        mine = flag(request, "mine")
        if not mine and not is_admin(request.user):
            raise PermissionDenied("只能查詢自己具名提出的案件。")
        queryset = selectors.tickets_queryset()
        if mine:
            queryset = queryset.filter(reporter=request.user)
        queryset = status_filter(request, queryset, IssueTicket.Status.values)
        queryset = status_filter(request, queryset, IssueTicket.TicketType.values, param="ticket_type", field="ticket_type")
        tree_id = int_param(request, "tree_id")
        if tree_id is not None:
            queryset = queryset.filter(tree_id=tree_id)

        stage = request.query_params.get("stage", "")
        if stage:
            if stage not in STAGES:
                raise ValidationError({"stage": [f"不支援的流程階段：{stage}"]})
            assigned = Exists(Assignment.objects.filter(ticket=OuterRef("pk")))
            accepted_open = Q(status=IssueTicket.Status.ACCEPTED, resolved_at__isnull=True)
            queryset = {
                "pending": lambda q: q.filter(status=IssueTicket.Status.SUBMITTED),
                "unassigned": lambda q: q.filter(accepted_open & ~Q(assigned)),
                "in_progress": lambda q: q.filter(accepted_open & Q(assigned)),
                "resolved": lambda q: q.filter(resolved_at__isnull=False),
                "cancelled": lambda q: q.filter(status=IssueTicket.Status.CANCELLED),
            }[stage](queryset)

        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.annotate(ticket_id_text=Cast("ticket_id", CharField())).filter(
                Q(ticket_id_text__icontains=search)
                | Q(issue_type__icontains=search)
                | Q(description__icontains=search)
                | Q(tree__address__icontains=search)
            )
        queryset = queryset.order_by("-created_at", "-ticket_id")
        return paginated(request, self, queryset, lambda page: [ticket_data(t, viewer=request.user) for t in page])

    def post(self, request):
        data = validated(TicketCreateSerializer, request)
        if not request.user.is_authenticated:
            data["anonymous"] = True
        ticket = services.create_report(user=request.user if request.user.is_authenticated else None, **data)
        return _ticket_response(ticket.pk, request.user, status.HTTP_201_CREATED)


class TicketDetailView(APIView):
    """GET：回報人、處理人員或管理員才能看。"""

    permission_classes = [IsAuthenticated]

    def get(self, request, ticket_id):
        ticket = get_or_404(selectors.tickets_queryset(), "找不到這筆案件。", pk=ticket_id)
        user = request.user
        if not is_admin(user) and ticket.reporter_id != user.pk:
            if not any(a.assignee_id == user.pk for a in ticket.assignments.all()):
                raise PermissionDenied("只能查詢自己具名提出或分派給自己的案件。")
        return Response(ticket_data(ticket, viewer=user))


class ScheduledTicketCreateView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request):
        data = validated(ScheduledCreateSerializer, request)
        ticket = services.create_scheduled(admin=request.user, **data)
        return _ticket_response(ticket.pk, request.user, status.HTTP_201_CREATED)


class TicketReviewView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, ticket_id):
        data = validated(TicketReviewSerializer, request)
        services.review_ticket(admin=request.user, ticket_id=ticket_id, action=data["action"])
        return _ticket_response(ticket_id, request.user)


class TicketCancelView(APIView):
    """POST {reason}：回報人（自己具名的回報）或管理員取消尚未結束的案件，保留取消紀錄。"""

    permission_classes = [IsAuthenticated]

    def post(self, request, ticket_id):
        data = validated(TicketCancelSerializer, request)
        services.cancel_ticket(user=request.user, ticket_id=ticket_id, reason=data["reason"])
        return _ticket_response(ticket_id, request.user)


class TicketAssignView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, ticket_id):
        data = validated(AssignmentCreateSerializer, request)
        services.assign_ticket(admin=request.user, ticket_id=ticket_id, **data)
        return _ticket_response(ticket_id, request.user)


class TicketResolveView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, ticket_id):
        services.resolve_ticket(ticket_id=ticket_id)
        return _ticket_response(ticket_id, request.user)


class TicketAssignableView(APIView):
    """GET：{adopter, workers}；adopter 為該樹目前的認養人，workers 只列服務範圍涵蓋該樹的人員。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request, ticket_id):
        ticket = get_or_404(IssueTicket.objects.select_related("tree"), "找不到這筆案件。", pk=ticket_id)
        adopter = selectors.current_adopter(ticket.tree_id)
        workers = Worker.objects.filter(
            user__in=selectors.workers_covering(ticket.tree.zipcode_id)
        ).order_by("user_id")
        return Response({
            "adopter": user_brief(adopter) if adopter is not None and adopter.is_active else None,
            "workers": worker_list_data(workers),
        })


# ---------------------------------------------------------------- 分派與維護結果

class MyAssignmentListView(APIView):
    """GET ?done=：處理人員（維護人員或認養人）的待辦或已完成清單，依期限由近到遠。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        done = flag(request, "done")
        assignments = selectors.assignments_queryset().filter(assignee=request.user)
        rows = [a for a in assignments if selectors.is_finished_assignment(a) == done]
        rows.sort(key=lambda a: (a.due_date, a.assignment_id), reverse=done)
        return Response([assignment_task_data(a) for a in rows])


class ResultCreateView(APIView):
    """POST {work_date, content, note, photo_urls}：只有被分派的處理人員可回報，回傳更新後的 AssignmentTask。"""

    permission_classes = [IsAuthenticated]

    def post(self, request, assignment_id):
        data = validated(ResultCreateSerializer, request)
        services.submit_result(user=request.user, assignment_id=assignment_id, **data)
        assignment = selectors.assignments_queryset().get(pk=assignment_id)
        return Response(assignment_task_data(assignment), status=status.HTTP_201_CREATED)


class ResultListView(APIView):
    """GET ?status=&ticket_id=（管理員）：MaintResultReviewItem 分頁。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request):
        queryset = status_filter(request, selectors.results_queryset(), MaintResult.Status.values)
        if request.query_params.get("status") == MaintResult.Status.PENDING:
            # 已取消案件的結果不需要再檢查
            queryset = queryset.exclude(assignment__ticket__status=IssueTicket.Status.CANCELLED)
        ticket_id = int_param(request, "ticket_id")
        if ticket_id is not None:
            queryset = queryset.filter(assignment__ticket_id=ticket_id)
        queryset = queryset.order_by("-submitted_at", "-result_id")
        return paginated(request, self, queryset, lambda page: [result_review_data(r) for r in page])


class ResultReviewView(APIView):
    """POST {status: approved|need_more, review_comment}（管理員）。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, result_id):
        data = validated(ResultReviewSerializer, request)
        services.review_result(admin=request.user, result_id=result_id, **data)
        return Response(result_review_data(selectors.results_queryset().get(pk=result_id)))
