"""案件 / 分派 / 維護結果的查詢（唯讀）與衍生狀態。"""

from django.db import connection
from django.db.models import Prefetch
from django.utils import timezone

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


OPEN_ASSIGNMENT_SQL = """
SELECT la.assignee_id,
       count(*) AS open_count,
       count(*) FILTER (WHERE la.due_date < %(today)s) AS overdue_count
FROM issue_ticket it
CROSS JOIN LATERAL (SELECT a.assignment_id, a.assignee_id, a.due_date FROM assignment a
                    WHERE a.ticket_id = it.ticket_id
                    ORDER BY a.assignment_id DESC LIMIT 1) la
WHERE it.status = %(accepted)s AND it.resolved_at IS NULL
  AND coalesce((SELECT m.status FROM maint_result m WHERE m.assignment_id = la.assignment_id
                ORDER BY m.result_id DESC LIMIT 1), %(need_more)s) = %(need_more)s
  {assignee_filter}
GROUP BY la.assignee_id
"""


def open_assignment_stats(today, user_ids=None):
    """各處理人員待處理的分派數與其中已逾期的數量：{user_id: (open_count, overdue_count)}。

    與 is_open_assignment 的定義相同（案件已受理未結案、為該案件最新的分派、
    最新結果不存在或需補件），但整個計數在資料庫中完成，不必把分派與其關聯資料載入 Python。
    user_ids 為 None 時統計所有人員。
    """
    params = {
        "today": today,
        "accepted": IssueTicket.Status.ACCEPTED,
        "need_more": MaintResult.Status.NEED_MORE,
    }
    assignee_filter = ""
    if user_ids is not None:
        params["user_ids"] = list(user_ids)
        assignee_filter = "AND la.assignee_id = ANY(%(user_ids)s)"
    with connection.cursor() as cursor:
        cursor.execute(OPEN_ASSIGNMENT_SQL.format(assignee_filter=assignee_filter), params)
        return {uid: (n_open, n_overdue) for uid, n_open, n_overdue in cursor.fetchall()}


def open_assignment_counts(user_ids):
    """各人員目前手上待處理的分派數，供管理員分派時參考負載。"""
    stats = open_assignment_stats(timezone.localdate(), user_ids)
    return {uid: stats.get(uid, (0, 0))[0] for uid in user_ids}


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
