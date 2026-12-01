"""案件 / 分派 / 維護結果的查詢（唯讀）與衍生狀態。"""

from django.db.models import Prefetch

from accounts.models import User

from .models import Assignment, IssueTicket, MaintResult


def _results_prefetch():
    return Prefetch("results", queryset=MaintResult.objects.select_related("reviewed_by").prefetch_related("photos"))


def tickets_queryset():
    assignments = Assignment.objects.select_related("assignee", "assigned_by").prefetch_related(_results_prefetch())
    return IssueTicket.objects.select_related("tree__zipcode", "reporter", "accepted_by", "cancelled_by").prefetch_related(
        "photos", Prefetch("assignments", queryset=assignments)
    )


def assignments_queryset():
    return Assignment.objects.select_related("assignee", "assigned_by", "ticket__tree").prefetch_related(
        _results_prefetch(),
        "ticket__photos",
        Prefetch("ticket__assignments", queryset=Assignment.objects.only("assignment_id", "ticket_id")),
    )


def results_queryset():
    return MaintResult.objects.select_related(
        "reviewed_by", "assignment__assignee", "assignment__ticket__tree"
    ).prefetch_related("photos")


# ---------------------------------------------------------------- 衍生狀態（使用已 prefetch 的資料）

def latest_assignment(ticket):
    """最新一次分派（assignment_id 遞增，取最大者）。"""
    assignments = list(ticket.assignments.all())
    return max(assignments, key=lambda a: a.assignment_id) if assignments else None


def latest_result(assignment):
    results = list(assignment.results.all())
    return max(results, key=lambda r: r.result_id) if results else None


def is_superseded(assignment):
    """案件之後又重新分派給別人時，舊分派不再需要處理。"""
    latest = latest_assignment(assignment.ticket)
    return latest is not None and latest.assignment_id != assignment.assignment_id


def is_open_assignment(assignment):
    """尚待處理人員動作的分派：案件已受理未結案、為最新分派，且最新結果不存在或需補件。

    與前端 mock 的 open_assignments / open_tasks 定義相同（待檢查 pending 不算）。
    """
    ticket = assignment.ticket
    if ticket.status != IssueTicket.Status.ACCEPTED or ticket.resolved_at is not None:
        return False
    if is_superseded(assignment):
        return False
    result = latest_result(assignment)
    return result is None or result.status == MaintResult.Status.NEED_MORE


def is_finished_assignment(assignment):
    """處理人員的「已完成」清單：案件已結案、結果已通過，或已改派他人。"""
    ticket = assignment.ticket
    if ticket.resolved_at is not None or ticket.status != IssueTicket.Status.ACCEPTED:
        return True
    if is_superseded(assignment):
        return True
    result = latest_result(assignment)
    return result is not None and result.status == MaintResult.Status.APPROVED


def open_assignment_counts(user_ids):
    """各人員目前手上待處理的分派數，供管理員分派時參考負載。"""
    counts = {uid: 0 for uid in user_ids}
    queryset = assignments_queryset().filter(
        assignee_id__in=list(user_ids), ticket__status=IssueTicket.Status.ACCEPTED, ticket__resolved_at__isnull=True
    )
    for assignment in queryset:
        if is_open_assignment(assignment):
            counts[assignment.assignee_id] += 1
    return counts


def current_adopter(tree_id):
    """目前認養該樹的使用者；沒有則為 None。"""
    from adoptions.models import Adoption

    adoption = (
        Adoption.objects.filter(application__tree_id=tree_id, released_at__isnull=True)
        .select_related("application__user")
        .first()
    )
    return adoption.application.user if adoption else None


def workers_covering(zipcode):
    """服務範圍（WORKER_AREA）涵蓋該郵遞區號、帳號啟用中的維護人員。"""
    return (
        User.objects.filter(
            role=User.Role.WORKER,
            account_status=User.AccountStatus.ACTIVE,
            worker_profile__areas__zipcode_id=zipcode,
        )
        .distinct()
        .order_by("user_id")
    )
