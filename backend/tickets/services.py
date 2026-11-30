"""案件流程的寫入操作（業務規則都集中在這裡）。

對應企畫書功能：
- 1.1.2-1 新增問題回報（具名 / 匿名）      → create_report
- 1.1.4-1 審核及分派案件                   → review_ticket / assign_ticket
- 1.1.4-3 建立定期維護案件                 → create_scheduled
- 1.1.3-3 / 1.1.2-5 回報維護結果           → submit_result
- 1.1.4-2 檢查案件處理結果、確認完成       → review_result / resolve_ticket
- 取消案件（回報人或管理員，結案前任何階段） → cancel_ticket
"""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from accounts.models import User, WorkerArea
from core.api import BusinessRuleError, get_or_404
from trees.models import Tree

from .models import Assignment, IssueTicket, MaintResult, ResultPhoto, TicketPhoto
from .selectors import current_adopter, latest_assignment, latest_result, tickets_queryset


def _active_tree(tree_id):
    tree = Tree.objects.filter(pk=tree_id).first()
    if tree is None or not tree.is_active:
        raise BusinessRuleError("請選擇一棵有效的路樹。")
    return tree


@transaction.atomic
def create_report(*, user, tree_id, issue_type, description=None, photo_urls=(), anonymous=False):
    tree = _active_tree(tree_id)
    ticket = IssueTicket.objects.create(
        tree=tree,
        ticket_type=IssueTicket.TicketType.REPORT,
        issue_type=issue_type,
        description=(description or "").strip() or None,
        # 匿名回報不與使用者建立關聯，回報人無法查詢後續進度
        reporter=None if anonymous else user,
    )
    TicketPhoto.objects.bulk_create([TicketPhoto(ticket=ticket, photo_url=url) for url in photo_urls])
    return ticket


@transaction.atomic
def create_scheduled(*, admin, tree_id, issue_type="", description=None):
    """定期維護：僅適用於沒有認養人的樹；reporter 為 NULL，由管理員建立故直接受理。"""
    tree = _active_tree(tree_id)
    if current_adopter(tree.pk) is not None:
        raise BusinessRuleError("這棵樹已有認養人，定期維護案件僅適用於無認養人的路樹。")
    now = timezone.now()
    return IssueTicket.objects.create(
        tree=tree,
        ticket_type=IssueTicket.TicketType.SCHEDULED,
        issue_type=issue_type or "定期維護",
        description=(description or "").strip() or None,
        reporter=None,
        created_at=now,
        status=IssueTicket.Status.ACCEPTED,
        accepted_by=admin,
        accepted_at=now,
    )


@transaction.atomic
def review_ticket(*, admin, ticket_id, action):
    ticket = get_or_404(IssueTicket.objects.select_for_update(), "找不到這筆案件。", pk=ticket_id)
    if ticket.status != IssueTicket.Status.SUBMITTED:
        raise BusinessRuleError("這筆案件已經審核過了。")
    ticket.status = IssueTicket.Status.ACCEPTED if action == "accept" else IssueTicket.Status.REJECTED
    ticket.accepted_by = admin
    ticket.accepted_at = timezone.now()
    ticket.save(update_fields=["status", "accepted_by", "accepted_at"])
    return ticket


def assignee_error(ticket, user):
    """回傳不可分派的原因；可分派則回傳 None。

    處理人員須為服務範圍涵蓋該樹郵遞區號的維護人員（企畫書 1.1.3-1：案件分派以維護範圍為依據），
    或該樹目前的認養人（企畫書 1.1.2-5：認養樹木的案件優先交由認養人處理）。
    """
    if not user.is_active:
        return "該使用者帳號已停用。"
    if user.role == User.Role.WORKER:
        if not WorkerArea.objects.filter(user_id=user.pk, zipcode_id=ticket.tree.zipcode_id).exists():
            return f"該維護人員的服務範圍不包含郵遞區號 {ticket.tree.zipcode_id}。"
        return None
    adopter = current_adopter(ticket.tree_id)
    if adopter is not None and adopter.pk == user.pk:
        return None
    return "處理人員須為服務範圍涵蓋該路樹的維護人員，或該路樹目前的認養人。"


@transaction.atomic
def assign_ticket(*, admin, ticket_id, assignee_id, due_date):
    ticket = get_or_404(IssueTicket.objects.select_for_update().select_related("tree"), "找不到這筆案件。", pk=ticket_id)
    if ticket.status != IssueTicket.Status.ACCEPTED:
        raise BusinessRuleError("只有已受理的案件可以分派。")
    if ticket.resolved_at is not None:
        raise BusinessRuleError("案件已結案，無法再分派。")
    assignee = User.objects.filter(pk=assignee_id).first()
    if assignee is None:
        raise BusinessRuleError("請選擇處理人員。")
    error = assignee_error(ticket, assignee)
    if error:
        raise BusinessRuleError(error)
    return Assignment.objects.create(ticket=ticket, assignee=assignee, assigned_by=admin, due_date=due_date)


@transaction.atomic
def resolve_ticket(*, ticket_id):
    get_or_404(IssueTicket.objects.select_for_update(), "找不到這筆案件。", pk=ticket_id)
    ticket = tickets_queryset().get(pk=ticket_id)
    if ticket.status != IssueTicket.Status.ACCEPTED:
        raise BusinessRuleError("只有已受理的案件可以結案。")
    if ticket.resolved_at is not None:
        raise BusinessRuleError("案件已結案。")
    assignment = latest_assignment(ticket)
    result = latest_result(assignment) if assignment else None
    if result is None or result.status != MaintResult.Status.APPROVED:
        raise BusinessRuleError("尚無通過檢查的維護結果，無法結案。")
    ticket.resolved_at = timezone.now()
    ticket.save(update_fields=["resolved_at"])
    return ticket


CLOSED_STATUS_MESSAGE = {
    IssueTicket.Status.REJECTED: "案件已不受理，無法取消。",
    IssueTicket.Status.CANCELLED: "案件已經取消了。",
}


def cancel_error(ticket, user):
    """回傳不可取消的原因；可取消則回傳 None。

    - 管理員：任何尚未結束的案件（含定期維護、匿名回報）
    - 回報人：自己具名提出的回報，不論是否已受理、分派或等待檢查
    - 已結案（resolved）、不受理、已取消的案件不能再取消，避免竄改已完成的紀錄
    """
    if ticket.status in CLOSED_STATUS_MESSAGE:
        return CLOSED_STATUS_MESSAGE[ticket.status]
    if ticket.resolved_at is not None:
        return "案件已結案，無法取消。"
    if user is None or not user.is_authenticated:
        return "請先登入。"
    if user.role == User.Role.ADMIN:
        return None
    if ticket.reporter_id is not None and ticket.reporter_id == user.pk:
        return None
    return "只有回報人或管理員可以取消這筆案件。"


@transaction.atomic
def cancel_ticket(*, user, ticket_id, reason):
    """取消案件：狀態改為 cancelled，記錄取消者、時間與原因；分派與維護結果保留作為歷史。"""
    ticket = get_or_404(IssueTicket.objects.select_for_update(), "找不到這筆案件。", pk=ticket_id)
    error = cancel_error(ticket, user)
    if error:
        is_owner = user.role == User.Role.ADMIN or ticket.reporter_id == user.pk
        raise BusinessRuleError(error) if is_owner else PermissionDenied(error)
    ticket.status = IssueTicket.Status.CANCELLED
    ticket.cancelled_by = user
    ticket.cancelled_at = timezone.now()
    ticket.cancel_reason = reason
    ticket.save(update_fields=["status", "cancelled_by", "cancelled_at", "cancel_reason"])
    return ticket


@transaction.atomic
def submit_result(*, user, assignment_id, work_date, content, note=None, photo_urls=()):
    assignment = get_or_404(Assignment.objects.select_related("ticket"), "找不到這筆分派。", pk=assignment_id)
    if assignment.assignee_id != user.pk:
        raise PermissionDenied("只能回報分派給自己的案件。")
    ticket = IssueTicket.objects.select_for_update().get(pk=assignment.ticket_id)
    if ticket.status != IssueTicket.Status.ACCEPTED or ticket.resolved_at is not None:
        raise BusinessRuleError("案件已結案或非處理中，無法回報結果。")
    latest_id = ticket.assignments.order_by("-assignment_id").values_list("assignment_id", flat=True)[0]
    if latest_id != assignment.assignment_id:
        raise BusinessRuleError("此案件已重新分派給其他人員，本分派不能再回報結果。")
    last = assignment.results.order_by("-result_id").first()
    if last is not None and last.status == MaintResult.Status.PENDING:
        raise BusinessRuleError("已有待檢查的結果，請等待管理員檢查後再補件。")
    if last is not None and last.status == MaintResult.Status.APPROVED:
        raise BusinessRuleError("維護結果已通過檢查，不需再回報。")
    if work_date < timezone.localtime(assignment.assigned_at).date():
        raise BusinessRuleError("維護日期不可早於分派日期。")

    result = MaintResult.objects.create(
        assignment=assignment, work_date=work_date, content=content, note=(note or "").strip() or None
    )
    ResultPhoto.objects.bulk_create([ResultPhoto(result=result, photo_url=url) for url in photo_urls])
    return result


@transaction.atomic
def review_result(*, admin, result_id, status, review_comment=None):
    result = get_or_404(
        MaintResult.objects.select_for_update().select_related("assignment__ticket"), "找不到這筆維護結果。", pk=result_id
    )
    if result.status != MaintResult.Status.PENDING:
        raise BusinessRuleError("此結果已檢查過。")
    if result.assignment.ticket.status == IssueTicket.Status.CANCELLED:
        raise BusinessRuleError("案件已取消，不需要再檢查維護結果。")
    result.status = status
    result.review_comment = (review_comment or "").strip() or None
    result.reviewed_by = admin
    result.reviewed_at = timezone.now()
    result.save(update_fields=["status", "review_comment", "reviewed_by", "reviewed_at"])
    return result
