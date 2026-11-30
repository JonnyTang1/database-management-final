"""認養相關 API（掛在 /api/adoptions/）。端點與前端 mock（frontend/src/api/mock/server.ts）一致。"""

from collections import defaultdict

from django.db.models import Case, IntegerField, Value, When
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import selectors, services
from .models import Adoption, AdoptionApplication, CareLog, LogPhoto, Suspension, Violation
from core.api import IsBusinessAdmin, flag, get_or_404, int_param, is_admin, paginated, status_filter, validated
from .serializers import (
    ApplicationCreateSerializer, CareLogCreateSerializer, CareLogReviewSerializer, ReviewSerializer,
    SuspensionCreateSerializer, SuspensionLiftSerializer, ViolationCreateSerializer, adopter_data, adoption_data, application_data,
    care_log_data, suspension_data, violation_data,
)


# ---------------------------------------------------------------- 認養申請

class ApplicationListCreateView(APIView):
    """GET ?mine=true&status=：一般使用者只能看自己的；管理員可看全部（附申請人歷史彙總）。
    POST {tree_id}：提出認養申請。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        mine = flag(request, "mine")
        if not mine and not is_admin(request.user):
            raise PermissionDenied("只能查詢自己的認養申請。")
        queryset = selectors.applications_with_applicant_stats()
        if mine:
            queryset = queryset.filter(user=request.user)
        queryset = status_filter(request, queryset, AdoptionApplication.Status.values)
        tree_id = int_param(request, "tree_id")
        if tree_id is not None:
            queryset = queryset.filter(tree_id=tree_id)
        queryset = queryset.order_by("-applied_at", "-application_id")
        return paginated(request, self, queryset, lambda page: [application_data(a) for a in page])

    def post(self, request):
        data = validated(ApplicationCreateSerializer, request)
        app = services.apply_for_adoption(user=request.user, tree_id=data["tree_id"])
        app = selectors.applications_with_applicant_stats().get(pk=app.pk)
        return Response(application_data(app), status=status.HTTP_201_CREATED)


class ApplicationReviewView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, pk):
        data = validated(ReviewSerializer, request)
        services.review_application(
            admin=request.user, application_id=pk, status=data["status"], review_note=data.get("review_note")
        )
        return Response(application_data(selectors.applications_with_applicant_stats().get(pk=pk)))


# ---------------------------------------------------------------- 認養關係

def _sorted_adoptions(queryset):
    """進行中的在前，再依認養開始時間由新到舊。"""
    return queryset.annotate(
        is_ended=Case(When(released_at__isnull=True, then=Value(0)), default=Value(1), output_field=IntegerField())
    ).order_by("is_ended", "-adopted_at", "-application_id")


class MyAdoptionListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = selectors.adoptions_with_stats().filter(application__user=request.user)
        return Response([adoption_data(a) for a in _sorted_adoptions(queryset)])


class AdoptionListView(APIView):
    """GET ?user_id=&tree_id=&current=true（管理員）。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request):
        queryset = selectors.adoptions_with_stats()
        user_id = int_param(request, "user_id")
        if user_id is not None:
            queryset = queryset.filter(application__user_id=user_id)
        tree_id = int_param(request, "tree_id")
        if tree_id is not None:
            queryset = queryset.filter(application__tree_id=tree_id)
        if flag(request, "current"):
            queryset = queryset.filter(released_at__isnull=True)
        return Response([adoption_data(a) for a in _sorted_adoptions(queryset)])


class AdoptionDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        adoption = get_or_404(selectors.adoptions_with_stats(), "找不到這筆認養。", pk=pk)
        if adoption.application.user_id != request.user.pk and not is_admin(request.user):
            raise PermissionDenied("只能查詢自己的認養。")
        return Response(adoption_data(adoption))


class AdoptionReleaseView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        services.release_adoption(actor=request.user, application_id=pk)
        return Response(adoption_data(selectors.adoptions_with_stats().get(pk=pk)))


# ---------------------------------------------------------------- 維護日誌

def _care_logs_queryset():
    return CareLog.objects.select_related("adoption__application__user", "adoption__application__tree", "reviewed_by")


def _care_logs_data(logs):
    logs = list(logs)
    photos = defaultdict(list)
    rows = LogPhoto.objects.filter(log_id__in=[log.log_id for log in logs]).order_by("photo_url")
    for log_id, url in rows.values_list("log_id", "photo_url"):
        photos[log_id].append(url)
    return [care_log_data(log, photos[log.log_id]) for log in logs]


class CareLogListCreateView(APIView):
    """GET ?mine=true&status=&application_id=；POST 提交日誌（認養人）。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        mine = flag(request, "mine")
        if not mine and not is_admin(request.user):
            raise PermissionDenied("只能查詢自己的維護日誌。")
        queryset = _care_logs_queryset()
        if mine:
            queryset = queryset.filter(adoption__application__user=request.user)
        queryset = status_filter(request, queryset, CareLog.Status.values)
        application_id = int_param(request, "application_id")
        if application_id is not None:
            queryset = queryset.filter(adoption_id=application_id)
        queryset = queryset.order_by("-submitted_at", "-log_id")
        return paginated(request, self, queryset, _care_logs_data)

    def post(self, request):
        data = validated(CareLogCreateSerializer, request)
        log = services.submit_care_log(user=request.user, **data)
        return Response(_care_logs_data(_care_logs_queryset().filter(pk=log.pk))[0], status=status.HTTP_201_CREATED)


class CareLogReviewView(APIView):
    """POST {status, points_earned}（管理員）。駁回時積分一律為 0。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, pk):
        data = validated(CareLogReviewSerializer, request)
        services.review_care_log(admin=request.user, log_id=pk, **data)
        return Response(_care_logs_data(_care_logs_queryset().filter(pk=pk))[0])


# ---------------------------------------------------------------- 違規

def _violations_queryset():
    return Violation.objects.select_related("adoption__application__user", "adoption__application__tree", "recorded_by")


class ViolationListCreateView(APIView):
    """GET ?mine=true 或管理員 ?user_id=&application_id=；POST 記錄違規（管理員）。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        mine = flag(request, "mine")
        if not mine and not is_admin(request.user):
            raise PermissionDenied("只能查詢自己的違規紀錄。")
        queryset = _violations_queryset()
        if mine:
            queryset = queryset.filter(adoption__application__user=request.user)
        user_id = int_param(request, "user_id")
        if user_id is not None:
            queryset = queryset.filter(adoption__application__user_id=user_id)
        application_id = int_param(request, "application_id")
        if application_id is not None:
            queryset = queryset.filter(adoption_id=application_id)
        queryset = queryset.order_by("-recorded_at", "-violation_id")
        return Response([violation_data(v) for v in queryset])

    def post(self, request):
        if not is_admin(request.user):
            raise PermissionDenied("此功能僅限管理員使用。")
        data = validated(ViolationCreateSerializer, request)
        violation = services.record_violation(admin=request.user, **data)
        return Response(violation_data(_violations_queryset().get(pk=violation.pk)), status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------- 停權

class AdopterSummaryView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request):
        return Response([adopter_data(u) for u in selectors.adopter_summaries()])


def _suspensions_data(suspensions):
    suspensions = list(suspensions)
    terminated = defaultdict(list)
    rows = Adoption.objects.filter(suspension_id__in=[s.suspension_id for s in suspensions]).order_by("application_id")
    for suspension_id, application_id in rows.values_list("suspension_id", "application_id"):
        terminated[suspension_id].append(application_id)
    return [suspension_data(s, terminated[s.suspension_id]) for s in suspensions]


class SuspensionListCreateView(APIView):
    """GET 停權紀錄；POST {user_id, reason, application_ids}（管理員）。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request):
        queryset = Suspension.objects.select_related("user", "suspended_by", "lifted_by").order_by(
            "-suspended_at", "-suspension_id"
        )
        active = request.query_params.get("active", "")
        if active in ("true", "false"):
            queryset = queryset.filter(lifted_at__isnull=(active == "true"))
        user_id = int_param(request, "user_id")
        if user_id is not None:
            queryset = queryset.filter(user_id=user_id)
        return Response(_suspensions_data(queryset))

    def post(self, request):
        data = validated(SuspensionCreateSerializer, request)
        suspension = services.suspend_adopter(admin=request.user, **data)
        queryset = Suspension.objects.select_related("user", "suspended_by", "lifted_by").filter(pk=suspension.pk)
        return Response(_suspensions_data(queryset)[0], status=status.HTTP_201_CREATED)


class MySuspensionListView(APIView):
    """GET：自己的停權紀錄（含已復權），最新在前；供「我的認養」顯示停權狀態。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Suspension.objects.select_related("user", "suspended_by", "lifted_by").filter(
            user=request.user
        ).order_by("-suspended_at", "-suspension_id")
        return Response(_suspensions_data(queryset))


class SuspensionLiftView(APIView):
    """POST {reason}（管理員）：復權，恢復申請認養的資格；停權紀錄與已終止的認養保留。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, pk):
        data = validated(SuspensionLiftSerializer, request)
        services.lift_suspension(admin=request.user, suspension_id=pk, reason=data["reason"])
        queryset = Suspension.objects.select_related("user", "suspended_by", "lifted_by").filter(pk=pk)
        return Response(_suspensions_data(queryset)[0])
