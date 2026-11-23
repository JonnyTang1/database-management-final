"""問題案件 / 分派 / 維護結果 API（ISSUE_TICKET、TICKET_PHOTO、ASSIGNMENT、MAINT_RESULT、RESULT_PHOTO）。"""

from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User

from .models import Assignment, IssueTicket, MaintResult, ResultPhoto, TicketPhoto
from .permissions import IsAdminRole, is_admin
from .serializers import (
    AssignmentCreateSerializer,
    MyAssignmentSerializer,
    ReporterTicketSerializer,
    ResultCreateSerializer,
    ResultReviewSerializer,
    ResultSerializer,
    ResultWithContextSerializer,
    ScheduledCreateSerializer,
    TicketCreateSerializer,
    TicketDetailSerializer,
    TicketReviewSerializer,
    TicketSerializer,
    UserBriefSerializer,
)
from .services import (
    PROGRESS_LABELS,
    current_adopters,
    delete_saved,
    eligible_assignee_error,
    latest_assignment,
    latest_result,
    open_assignment_count_map,
    save_photos,
    ticket_progress,
    validate_photos,
    workers_covering,
)

PARSERS = [JSONParser, MultiPartParser, FormParser]


def ticket_queryset():
    results = MaintResult.objects.select_related("reviewed_by").prefetch_related("photos")
    assignments = Assignment.objects.select_related("assignee", "assigned_by").prefetch_related(
        Prefetch("results", queryset=results)
    )
    return IssueTicket.objects.select_related("tree", "reporter", "accepted_by").prefetch_related(
        "photos", Prefetch("assignments", queryset=assignments)
    )


def assignment_queryset():
    results = MaintResult.objects.select_related("reviewed_by").prefetch_related("photos")
    return Assignment.objects.select_related(
        "assignee", "assigned_by", "ticket__tree", "ticket__accepted_by"
    ).prefetch_related(
        Prefetch("results", queryset=results),
        "ticket__photos",
        Prefetch("ticket__assignments", queryset=Assignment.objects.prefetch_related("results")),
    )


def result_queryset():
    return MaintResult.objects.select_related(
        "reviewed_by", "assignment__assignee", "assignment__ticket"
    ).prefetch_related("photos")


def admin_detail(ticket):
    return TicketDetailSerializer(ticket, context={"include_reporter": True}).data


def parse_bool(value):
    if value is None:
        return None
    return str(value).strip().lower() in ("1", "true", "yes")


# ======================================================================= 案件
class TicketListCreateView(APIView):
    """
    GET  /api/tickets/   管理員：列出所有案件（可篩選）
    POST /api/tickets/   新增問題回報（未登入或 is_anonymous=true 時為匿名回報）
    """

    parser_classes = PARSERS

    def get_permissions(self):
        return [AllowAny()] if self.request.method == "POST" else [IsAdminRole()]

    def get(self, request):
        qs = ticket_queryset()
        p = request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("ticket_type"):
            qs = qs.filter(ticket_type=p["ticket_type"])
        if p.get("tree_id"):
            qs = qs.filter(tree_id=p["tree_id"])
        if p.get("issue_type"):
            qs = qs.filter(issue_type__icontains=p["issue_type"])
        if p.get("zipcode"):
            qs = qs.filter(tree__zipcode_id=p["zipcode"])
        resolved = parse_bool(p.get("resolved"))
        if resolved is not None:
            qs = qs.filter(resolved_at__isnull=not resolved)
        tickets = list(qs)
        if p.get("progress"):
            tickets = [t for t in tickets if ticket_progress(t) == p["progress"]]
        return Response(TicketSerializer(tickets, many=True, context={"include_reporter": True}).data)

    def post(self, request):
        ser = TicketCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        files = request.FILES.getlist("photos")
        validate_photos(files)
        data = ser.validated_data
        anonymous = data["is_anonymous"] or not request.user.is_authenticated

        saved = []
        try:
            with transaction.atomic():
                ticket = IssueTicket.objects.create(
                    tree_id=data["tree_id"],
                    ticket_type=IssueTicket.TicketType.REPORT,
                    issue_type=data["issue_type"],
                    description=data.get("description") or None,
                    reporter=None if anonymous else request.user,
                )
                for url in save_photos(files, f"tickets/{ticket.ticket_id}", saved):
                    TicketPhoto.objects.create(ticket=ticket, photo_url=url)
        except Exception:
            delete_saved(saved)
            raise

        ticket = ticket_queryset().get(pk=ticket.pk)
        if anonymous:
            return Response(
                {
                    "ticket_id": ticket.ticket_id,
                    "is_anonymous": True,
                    "created_at": serializers.DateTimeField().to_representation(ticket.created_at),
                    "photos": [p.photo_url for p in ticket.photos.all()],
                    "detail": "匿名回報已送出；匿名案件無法查詢後續進度",
                },
                status=status.HTTP_201_CREATED,
            )
        return Response(ReporterTicketSerializer(ticket).data, status=status.HTTP_201_CREATED)


class MyTicketListView(APIView):
    """GET /api/tickets/mine/：自己具名提出的案件與處理進度。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = ticket_queryset().filter(reporter=request.user)
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response(ReporterTicketSerializer(qs, many=True).data)


class TicketDetailView(APIView):
    """GET /api/tickets/<id>/：管理員、案件的處理人員、具名回報人可查詢；內容依身分不同。"""

    permission_classes = [IsAuthenticated]

    def get(self, request, ticket_id):
        ticket = get_object_or_404(ticket_queryset(), pk=ticket_id)
        user = request.user
        if is_admin(user):
            return Response(admin_detail(ticket))
        if any(a.assignee_id == user.user_id for a in ticket.assignments.all()):
            return Response(TicketDetailSerializer(ticket, context={"include_admin_info": True}).data)
        if ticket.reporter_id == user.user_id:
            return Response(ReporterTicketSerializer(ticket).data)
        raise PermissionDenied("無權查看此案件")


class ScheduledTicketCreateView(APIView):
    """POST /api/tickets/scheduled/：管理員批次建立定期維護案件（直接為已受理）。"""

    permission_classes = [IsAdminRole]

    def post(self, request):
        ser = ScheduledCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        now = timezone.now()
        with transaction.atomic():
            created = [
                IssueTicket.objects.create(
                    tree_id=tree_id,
                    ticket_type=IssueTicket.TicketType.SCHEDULED,
                    issue_type=data["issue_type"],
                    description=data.get("description") or None,
                    reporter=None,
                    created_at=now,
                    status=IssueTicket.Status.ACCEPTED,
                    accepted_by=request.user,
                    accepted_at=now,
                )
                for tree_id in data["tree_ids"]
            ]
        tickets = ticket_queryset().filter(pk__in=[t.pk for t in created]).order_by("ticket_id")
        return Response(
            TicketSerializer(tickets, many=True, context={"include_reporter": True}).data,
            status=status.HTTP_201_CREATED,
        )


class TicketReviewView(APIView):
    """POST /api/tickets/<id>/review/ {decision: accept|reject}：管理員受理或不受理回報。"""

    permission_classes = [IsAdminRole]

    def post(self, request, ticket_id):
        ser = TicketReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            ticket = get_object_or_404(IssueTicket.objects.select_for_update(), pk=ticket_id)
            if ticket.status != IssueTicket.Status.SUBMITTED:
                raise ValidationError({"detail": f"案件目前狀態為 {ticket.status}，只能審核 submitted 的案件"})
            ticket.status = (
                IssueTicket.Status.ACCEPTED if ser.validated_data["decision"] == "accept" else IssueTicket.Status.REJECTED
            )
            ticket.accepted_by = request.user
            ticket.accepted_at = timezone.now()
            ticket.save(update_fields=["status", "accepted_by", "accepted_at"])
        return Response(admin_detail(ticket_queryset().get(pk=ticket_id)))


class TicketCandidatesView(APIView):
    """GET /api/tickets/<id>/candidates/：管理員分派前查詢可分派人員（認養人優先、服務範圍涵蓋該區的維護人員）。"""

    permission_classes = [IsAdminRole]

    def get(self, request, ticket_id):
        ticket = get_object_or_404(IssueTicket.objects.select_related("tree"), pk=ticket_id)
        adopters = [u for u in current_adopters(ticket.tree_id) if u.is_active]
        workers = list(workers_covering(ticket.tree.zipcode_id))
        counts = open_assignment_count_map([u.user_id for u in adopters + workers])

        def row(u, **extra):
            return {**UserBriefSerializer(u).data, "open_assignments": counts.get(u.user_id, 0), **extra}

        return Response(
            {
                "ticket_id": ticket.ticket_id,
                "tree_id": ticket.tree_id,
                "zipcode": ticket.tree.zipcode_id,
                "adopters": [row(u) for u in adopters],
                "workers": [
                    row(u, employment_type=u.worker_profile.employment_type, area_source=u.worker_profile.area_source)
                    for u in workers
                ],
            }
        )


class TicketAssignView(APIView):
    """POST /api/tickets/<id>/assignments/ {assignee_id, due_date}：管理員分派（或重新分派）案件。"""

    permission_classes = [IsAdminRole]

    def post(self, request, ticket_id):
        ser = AssignmentCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        with transaction.atomic():
            ticket = get_object_or_404(IssueTicket.objects.select_for_update(), pk=ticket_id)
            if ticket.status != IssueTicket.Status.ACCEPTED:
                raise ValidationError({"detail": "案件須先受理（accepted）才能分派"})
            if ticket.resolved_at:
                raise ValidationError({"detail": "案件已結案，無法再分派"})
            assignee = User.objects.filter(pk=data["assignee_id"]).first()
            if assignee is None:
                raise ValidationError({"assignee_id": "使用者不存在"})
            err = eligible_assignee_error(ticket, assignee)
            if err:
                raise ValidationError({"assignee_id": err})
            Assignment.objects.create(
                ticket=ticket, assignee=assignee, assigned_by=request.user, due_date=data["due_date"]
            )
        return Response(admin_detail(ticket_queryset().get(pk=ticket_id)), status=status.HTTP_201_CREATED)


class TicketResolveView(APIView):
    """POST /api/tickets/<id>/resolve/：管理員確認完成（最新分派的最新結果須已通過）。"""

    permission_classes = [IsAdminRole]

    def post(self, request, ticket_id):
        with transaction.atomic():
            get_object_or_404(IssueTicket.objects.select_for_update(), pk=ticket_id)
            ticket = ticket_queryset().get(pk=ticket_id)
            if ticket.status != IssueTicket.Status.ACCEPTED:
                raise ValidationError({"detail": "只有已受理的案件可以結案"})
            if ticket.resolved_at:
                raise ValidationError({"detail": "案件已結案"})
            assignment = latest_assignment(ticket)
            result = latest_result(assignment) if assignment else None
            if result is None or result.status != MaintResult.Status.APPROVED:
                raise ValidationError({"detail": "最新一次分派的維護結果尚未檢查通過，無法結案"})
            ticket.resolved_at = timezone.now()
            ticket.save(update_fields=["resolved_at"])
        return Response(admin_detail(ticket_queryset().get(pk=ticket_id)))


# ======================================================================= 分派
class MyAssignmentListView(APIView):
    """GET /api/assignments/mine/[?active=true]：分派給我的案件。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        assignments = list(assignment_queryset().filter(assignee=request.user))
        data = MyAssignmentSerializer(assignments, many=True).data
        active = parse_bool(request.query_params.get("active"))
        if active is not None:
            data = [d for d in data if d["is_current"] == active]
        return Response(data)


class AssignmentDetailView(APIView):
    """GET /api/assignments/<id>/：處理人員本人或管理員。"""

    permission_classes = [IsAuthenticated]

    def get(self, request, assignment_id):
        assignment = get_object_or_404(assignment_queryset(), pk=assignment_id)
        if not (is_admin(request.user) or assignment.assignee_id == request.user.user_id):
            raise PermissionDenied("無權查看此分派")
        return Response(MyAssignmentSerializer(assignment).data)


class ResultCreateView(APIView):
    """POST /api/assignments/<id>/results/：處理人員回報維護結果（work_date, content, note, photos[]）。"""

    permission_classes = [IsAuthenticated]
    parser_classes = PARSERS

    def post(self, request, assignment_id):
        ser = ResultCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        files = request.FILES.getlist("photos")
        validate_photos(files)
        data = ser.validated_data

        saved = []
        try:
            with transaction.atomic():
                assignment = get_object_or_404(Assignment.objects.select_related("ticket"), pk=assignment_id)
                if assignment.assignee_id != request.user.user_id:
                    raise PermissionDenied("只有被分派的處理人員可以回報結果")
                ticket = IssueTicket.objects.select_for_update().get(pk=assignment.ticket_id)
                if ticket.status != IssueTicket.Status.ACCEPTED or ticket.resolved_at:
                    raise ValidationError({"detail": "案件已結案或非處理中，無法回報結果"})
                latest_id = ticket.assignments.order_by("-assignment_id").values_list("assignment_id", flat=True)[0]
                if latest_id != assignment.assignment_id:
                    raise ValidationError({"detail": "此案件已重新分派給其他人員，本分派不能再回報結果"})
                if assignment.results.filter(status=MaintResult.Status.PENDING).exists():
                    raise ValidationError({"detail": "已有待檢查的結果，請等待管理員檢查後再補件"})
                if data["work_date"] < timezone.localtime(assignment.assigned_at).date():
                    raise ValidationError({"work_date": "維護日期不可早於分派日期"})
                result = MaintResult.objects.create(
                    assignment=assignment,
                    work_date=data["work_date"],
                    content=data["content"],
                    note=data.get("note") or None,
                )
                for url in save_photos(files, f"results/{result.result_id}", saved):
                    ResultPhoto.objects.create(result=result, photo_url=url)
        except Exception:
            delete_saved(saved)
            raise
        return Response(ResultSerializer(result_queryset().get(pk=result.pk)).data, status=status.HTTP_201_CREATED)


# ======================================================================= 維護結果
class ResultListView(APIView):
    """GET /api/results/[?status=pending&ticket_id=]：管理員檢查維護結果。"""

    permission_classes = [IsAdminRole]

    def get(self, request):
        qs = result_queryset().select_related("assignment__ticket")
        p = request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("ticket_id"):
            qs = qs.filter(assignment__ticket_id=p["ticket_id"])
        if p.get("assignee_id"):
            qs = qs.filter(assignment__assignee_id=p["assignee_id"])
        return Response(ResultWithContextSerializer(qs, many=True).data)


class ResultDetailView(APIView):
    """GET /api/results/<id>/：管理員或該結果的處理人員。"""

    permission_classes = [IsAuthenticated]

    def get(self, request, result_id):
        result = get_object_or_404(result_queryset(), pk=result_id)
        if not (is_admin(request.user) or result.assignment.assignee_id == request.user.user_id):
            raise PermissionDenied("無權查看此結果")
        return Response(ResultWithContextSerializer(result).data)


class ResultReviewView(APIView):
    """POST /api/results/<id>/review/ {status: approved|need_more, review_comment}：管理員檢查維護結果。"""

    permission_classes = [IsAdminRole]

    def post(self, request, result_id):
        ser = ResultReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            result = get_object_or_404(MaintResult.objects.select_for_update(), pk=result_id)
            if result.status != MaintResult.Status.PENDING:
                raise ValidationError({"detail": "此結果已檢查過"})
            result.status = ser.validated_data["status"]
            result.review_comment = ser.validated_data.get("review_comment") or None
            result.reviewed_by = request.user
            result.reviewed_at = timezone.now()
            result.save(update_fields=["status", "review_comment", "reviewed_by", "reviewed_at"])
        return Response(ResultWithContextSerializer(result_queryset().get(pk=result_id)).data)


class ProgressChoicesView(APIView):
    """GET /api/tickets/progress-choices/：進度代碼與中文說明（供前端顯示）。"""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(PROGRESS_LABELS)
