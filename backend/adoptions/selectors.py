"""認養相關的查詢（唯讀）。

積分是衍生資料（企畫書假設 A7：累積積分 = Σ points_earned − Σ points_deducted），
不另存欄位，而是以相關子查詢（correlated subquery）在查詢時算出，避免
JOIN 多張一對多資料表時造成 SUM / COUNT 重複計算。
"""

from django.db.models import (
    Count, DateField, DateTimeField, Exists, F, IntegerField, Max, OuterRef, Subquery, Sum, Value,
)
from django.db.models.functions import Coalesce

from accounts.models import User

from .models import Adoption, AdoptionApplication, CareLog, Suspension, Violation


def _scalar(queryset, group_by, aggregate, output_field):
    """把「依 group_by 分組後的單一彙總值」包成可放進 annotate 的子查詢。"""
    return Subquery(
        queryset.order_by().values(group_by).annotate(value=aggregate).values("value")[:1],
        output_field=output_field,
    )


def _int(queryset, group_by, aggregate):
    return Coalesce(_scalar(queryset, group_by, aggregate, IntegerField()), Value(0))


# ---------------------------------------------------------------- 單筆認養的彙總

def adoptions_with_stats(queryset=None):
    queryset = Adoption.objects.all() if queryset is None else queryset
    logs = CareLog.objects.filter(adoption=OuterRef("pk"))
    approved = logs.filter(status=CareLog.Status.APPROVED)
    violations = Violation.objects.filter(adoption=OuterRef("pk"))
    return queryset.select_related("application__user", "application__tree").annotate(
        stat_points_earned=_int(approved, "adoption", Sum("points_earned")),
        stat_points_deducted=_int(violations, "adoption", Sum("points_deducted")),
        stat_log_count=_int(logs, "adoption", Count("log_id")),
        stat_violation_count=_int(violations, "adoption", Count("violation_id")),
        stat_last_log_date=_scalar(approved, "adoption", Max("work_date"), DateField()),
    )


# ---------------------------------------------------------------- 使用者層級的彙總

def user_stats(user_ref, prefix):
    """以 OuterRef(user_ref) 指向的使用者計算其名下全部認養的彙總。

    回傳 annotate 用的 dict，鍵為 {prefix}current_adoptions、{prefix}points_earned、
    {prefix}points_deducted、{prefix}violation_count、{prefix}suspended（目前停權中）、
    {prefix}suspension_count（歷來停權次數，含已復權）。
    """
    user = OuterRef(user_ref)
    current = Adoption.objects.filter(application__user=user, released_at__isnull=True)
    approved = CareLog.objects.filter(adoption__application__user=user, status=CareLog.Status.APPROVED)
    violations = Violation.objects.filter(adoption__application__user=user)
    return {
        f"{prefix}current_adoptions": _int(current, "application__user", Count("application")),
        f"{prefix}points_earned": _int(approved, "adoption__application__user", Sum("points_earned")),
        f"{prefix}points_deducted": _int(violations, "adoption__application__user", Sum("points_deducted")),
        f"{prefix}violation_count": _int(violations, "adoption__application__user", Count("violation_id")),
        f"{prefix}suspended": Exists(Suspension.objects.filter(user=user, lifted_at__isnull=True)),
        f"{prefix}suspension_count": _int(Suspension.objects.filter(user=user), "user", Count("suspension_id")),
    }


def applications_with_applicant_stats(queryset=None):
    """管理員審核申請時，一併提供申請人過去的認養紀錄、評分與目前認養數量（功能 1.1.4-4）。"""
    queryset = AdoptionApplication.objects.all() if queryset is None else queryset
    return queryset.select_related("user", "tree", "reviewed_by").annotate(**user_stats("user", "applicant_"))


def adopter_summaries():
    """曾經有認養關係的使用者，依違規數由多到少、積分由低到高排序（停權管理用）。"""
    has_adoption = Adoption.objects.filter(application__user=OuterRef("pk"))
    violations = Violation.objects.filter(adoption__application__user=OuterRef("pk"))
    return (
        User.objects.filter(Exists(has_adoption))
        .annotate(
            **user_stats("pk", "s_"),
            s_last_violation_at=_scalar(
                violations, "adoption__application__user", Max("recorded_at"), DateTimeField()
            ),
        )
        .annotate(s_total_points=F("s_points_earned") - F("s_points_deducted"))
        .order_by("-s_violation_count", "s_total_points", "user_id")
    )


def has_active_suspension(user_id):
    """目前是否停權中（有尚未復權的停權紀錄）。"""
    return Suspension.objects.filter(user_id=user_id, lifted_at__isnull=True).exists()


def current_adoption_of_tree(tree_id):
    return Adoption.objects.filter(application__tree_id=tree_id, released_at__isnull=True).first()
