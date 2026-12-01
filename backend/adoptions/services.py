"""認養相關的寫入操作（業務規則都集中在這裡）。

對應企畫書功能：
- 1.1.2-3 申請認養樹木          → apply_for_adoption
- 1.1.4-4 審核認養申請          → review_application
- 1.1.2-4 提交維護日誌          → submit_care_log
- 1.1.4-5 審核日誌、記錄違規    → review_care_log / record_violation
- 1.1.4-7 管理認養停權          → suspend_adopter / lift_suspension（復權）
- （補充）認養人自願結束認養    → release_adoption
- 1.1.4-8 路樹軟刪除時結束認養  → end_adoptions_for_removed_tree（供 trees 呼叫）

並行控制：凡是會改變「某棵樹目前是否有認養人」的操作，都先以 SELECT ... FOR UPDATE
鎖住該棵 TREES 列，讓同一棵樹的申請、核准、結束、停權依序執行，不會同時核准兩位
認養人。trees.services.deactivate_tree 也鎖同一列，因此與軟刪除也不會互相覆蓋。
"""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from accounts.models import User
from tickets.models import IssueTicket
from trees.models import Tree

from .models import Adoption, AdoptionApplication, CareLog, LogPhoto, Suspension, Violation
from core.api import BusinessRuleError, get_or_404, is_admin
from .selectors import current_adoption_of_tree, has_active_suspension

AUTO_REJECT_TAKEN = "此路樹已由其他申請人認養，系統自動駁回。"
AUTO_REJECT_SUSPENDED = "申請人已被停權，系統自動駁回。"
AUTO_REJECT_TREE_REMOVED = "路樹已移除，系統自動駁回。"


def _lock_tree(tree_id):
    return Tree.objects.select_for_update().filter(pk=tree_id).first()


def _reopen_tree(tree_id):
    """認養結束後，對應路樹若仍在使用則重新開放申請。"""
    Tree.objects.filter(pk=tree_id, is_active=True).update(adoption_open=True)


# ---------------------------------------------------------------- 認養申請

@transaction.atomic
def apply_for_adoption(*, user, tree_id):
    if user.role != User.Role.GENERAL:
        raise PermissionDenied("只有一般使用者可以申請認養。")
    if has_active_suspension(user.pk):
        raise BusinessRuleError("帳號目前停權中，無法提出新的認養申請；如需恢復資格請與管理員聯繫。")

    tree = _lock_tree(tree_id)
    if tree is None or not tree.is_active:
        raise BusinessRuleError("請選擇一棵有效的路樹。")
    if not tree.adoption_open:
        raise BusinessRuleError("這棵樹目前未開放認養。")
    if current_adoption_of_tree(tree.pk):
        raise BusinessRuleError("這棵樹已經有認養人了。")
    if AdoptionApplication.objects.filter(
        user=user, tree=tree, status=AdoptionApplication.Status.SUBMITTED
    ).exists():
        raise BusinessRuleError("你已經對這棵樹提出申請，請等待審核。")

    return AdoptionApplication.objects.create(user=user, tree=tree)


@transaction.atomic
def review_application(*, admin, application_id, status, review_note=None):
    app = get_or_404(
        AdoptionApplication.objects.select_for_update(), "找不到這筆申請。", pk=application_id
    )
    if app.status != AdoptionApplication.Status.SUBMITTED:
        raise BusinessRuleError("這筆申請已經審核過了。")

    now = timezone.now()
    if status == AdoptionApplication.Status.APPROVED:
        tree = _lock_tree(app.tree_id)
        if not tree.is_active:
            raise BusinessRuleError("這棵樹已經移除，無法核准。")
        if current_adoption_of_tree(tree.pk):
            raise BusinessRuleError("這棵樹已經有認養人了。")
        applicant = app.user
        if not applicant.is_active:
            raise BusinessRuleError("申請人的帳號已停用，無法核准。")
        if has_active_suspension(applicant.pk):
            raise BusinessRuleError("申請人目前停權中，無法核准；如需核准請先為其復權。")

    app.status = status
    app.reviewed_by = admin
    app.reviewed_at = now
    app.review_note = (review_note or "").strip() or None
    app.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note"])

    if status == AdoptionApplication.Status.APPROVED:
        Adoption.objects.create(application=app, adopted_at=now)
        # 已有認養人：關閉開放認養，並駁回同一棵樹其他審核中的申請
        Tree.objects.filter(pk=app.tree_id).update(adoption_open=False)
        AdoptionApplication.objects.filter(
            tree_id=app.tree_id, status=AdoptionApplication.Status.SUBMITTED
        ).update(status=AdoptionApplication.Status.REJECTED, reviewed_by=admin, reviewed_at=now,
                 review_note=AUTO_REJECT_TAKEN)
    return app


# ---------------------------------------------------------------- 認養關係

@transaction.atomic
def release_adoption(*, actor, application_id):
    """認養人（或管理員）自願結束認養；end_reason = voluntary。"""
    adoption = get_or_404(
        Adoption.objects.select_for_update(), "找不到這筆認養。", pk=application_id
    )
    app = adoption.application
    if app.user_id != actor.pk and not is_admin(actor):
        raise PermissionDenied("只能結束自己的認養。")
    if adoption.released_at is not None:
        raise BusinessRuleError("這筆認養已經結束了。")

    _lock_tree(app.tree_id)
    adoption.released_at = timezone.now()
    adoption.end_reason = Adoption.EndReason.VOLUNTARY
    adoption.save(update_fields=["released_at", "end_reason"])
    _reopen_tree(app.tree_id)
    return adoption


def end_adoptions_for_removed_tree(tree):
    """路樹軟刪除時呼叫（需在 trees.services.deactivate_tree 的交易內、已鎖住該列）。

    結束進行中的認養（end_reason = tree_removed）並駁回審核中的申請。
    """
    now = timezone.now()
    Adoption.objects.filter(application__tree=tree, released_at__isnull=True).update(
        released_at=now, end_reason=Adoption.EndReason.TREE_REMOVED
    )
    AdoptionApplication.objects.filter(tree=tree, status=AdoptionApplication.Status.SUBMITTED).update(
        status=AdoptionApplication.Status.REJECTED, reviewed_at=now, review_note=AUTO_REJECT_TREE_REMOVED
    )


# ---------------------------------------------------------------- 維護日誌

@transaction.atomic
def submit_care_log(*, user, application_id, work_date, content, note=None, photo_urls=()):
    adoption = Adoption.objects.select_related("application").filter(pk=application_id).first()
    if adoption is None:
        raise BusinessRuleError("找不到這筆認養。")
    if adoption.application.user_id != user.pk:
        raise PermissionDenied("只能為自己的認養提交日誌。")
    if adoption.released_at is not None:
        raise BusinessRuleError("這筆認養已經結束，無法再提交日誌。")
    if work_date > timezone.localdate():
        raise BusinessRuleError("維護日期不能是未來日期。")
    if work_date < timezone.localdate(adoption.adopted_at):
        raise BusinessRuleError("維護日期不能早於認養開始日期。")

    log = CareLog.objects.create(
        adoption=adoption, work_date=work_date, content=content, note=(note or "").strip() or None
    )
    urls = list(dict.fromkeys(u.strip() for u in photo_urls if u and u.strip()))  # 去除空白與重複
    LogPhoto.objects.bulk_create([LogPhoto(log=log, photo_url=url) for url in urls])
    return log


@transaction.atomic
def review_care_log(*, admin, log_id, status, points_earned=0):
    log = get_or_404(CareLog.objects.select_for_update(), "找不到這筆日誌。", pk=log_id)
    if log.status != CareLog.Status.SUBMITTED:
        raise BusinessRuleError("這筆日誌已經審核過了。")
    log.status = status
    # 企畫書 2.4.2：status = rejected 時 points_earned 必為 0
    log.points_earned = points_earned if status == CareLog.Status.APPROVED else 0
    log.reviewed_by = admin
    log.reviewed_at = timezone.now()
    log.save(update_fields=["status", "points_earned", "reviewed_by", "reviewed_at"])
    return log


# ---------------------------------------------------------------- 違規與停權

def record_violation(*, admin, application_id, reason, points_deducted, ticket_id=None):
    adoption = Adoption.objects.select_related("application").filter(pk=application_id).first()
    if adoption is None:
        raise BusinessRuleError("找不到這筆認養。")
    if ticket_id is not None:
        ticket = IssueTicket.objects.filter(pk=ticket_id).first()
        if ticket is None:
            raise BusinessRuleError("找不到這筆案件。")
        if ticket.tree_id != adoption.application.tree_id:
            raise BusinessRuleError("這筆案件不是此認養路樹的案件。")
    return Violation.objects.create(
        adoption=adoption, ticket_id=ticket_id, reason=reason, points_deducted=points_deducted, recorded_by=admin
    )


@transaction.atomic
def suspend_adopter(*, admin, user_id, reason, application_ids=()):
    """終止認養人名下一筆或數筆認養資格，保存停權原因並讓樹木重新開放申請。"""
    target = User.objects.filter(pk=user_id).first()
    if target is None:
        raise BusinessRuleError("找不到這位使用者。")

    current = list(
        Adoption.objects.select_for_update(of=("self",))
        .filter(application__user=target, released_at__isnull=True)
        .select_related("application")
    )
    if application_ids:
        current_ids = {a.application_id for a in current}
        unknown = sorted(set(application_ids) - current_ids)
        if unknown:
            raise BusinessRuleError(
                "以下認養不是此使用者進行中的認養：" + "、".join(str(i) for i in unknown)
            )
        targets = [a for a in current if a.application_id in set(application_ids)]
    else:
        targets = current
    if not targets:
        raise BusinessRuleError("這位使用者目前沒有可終止的認養。")

    now = timezone.now()
    suspension = Suspension.objects.create(user=target, reason=reason, suspended_by=admin, suspended_at=now)
    for adoption in sorted(targets, key=lambda a: a.application.tree_id):  # 固定鎖定順序
        _lock_tree(adoption.application.tree_id)
        adoption.released_at = now
        adoption.end_reason = Adoption.EndReason.SUSPENDED
        adoption.suspension = suspension
        adoption.save(update_fields=["released_at", "end_reason", "suspension"])
        _reopen_tree(adoption.application.tree_id)

    # 停權後不得再提出申請，故一併駁回其審核中的申請
    AdoptionApplication.objects.filter(user=target, status=AdoptionApplication.Status.SUBMITTED).update(
        status=AdoptionApplication.Status.REJECTED, reviewed_by=admin, reviewed_at=now,
        review_note=AUTO_REJECT_SUSPENDED,
    )
    return suspension


@transaction.atomic
def lift_suspension(*, admin, suspension_id, reason):
    """復權：記錄復權時間、管理員與原因，恢復該使用者申請認養的資格。

    只恢復「之後可以再申請」的資格；停權時終止的認養、自動駁回的申請都維持原狀，
    原有的停權紀錄也保留，供日後審核申請時參考。
    """
    suspension = get_or_404(Suspension.objects.select_for_update(), "找不到這筆停權紀錄。", pk=suspension_id)
    if suspension.lifted_at is not None:
        raise BusinessRuleError("這筆停權已經復權了。")
    suspension.lifted_at = timezone.now()
    suspension.lifted_by = admin
    suspension.lift_reason = reason
    suspension.save(update_fields=["lifted_at", "lifted_by", "lift_reason"])
    return suspension
