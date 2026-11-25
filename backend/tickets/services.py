"""案件流程的共用邏輯：進度判斷、照片儲存、可分派人員判斷。"""

import os
import uuid

from django.core.files.storage import default_storage
from rest_framework.exceptions import ValidationError

from accounts.models import User, Worker
from adoptions.models import Adoption

from .models import IssueTicket, MaintResult

ALLOWED_PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
MAX_PHOTO_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_PHOTOS = 10

# 案件處理進度（由 status / resolved_at / 分派 / 維護結果推導，不另存欄位）
PROGRESS_LABELS = {
    "pending_review": "待管理員審核",
    "rejected": "不受理",
    "awaiting_assignment": "已受理，待分派",
    "in_progress": "處理中",
    "result_submitted": "已回報結果，待檢查",
    "need_more": "需補件",
    "result_approved": "結果已通過，待確認結案",
    "completed": "已完成",
}


def latest_assignment(ticket):
    """最新一次分派（assignment_id 遞增，取最大者）；使用已 prefetch 的資料。"""
    assignments = list(ticket.assignments.all())
    return max(assignments, key=lambda a: a.assignment_id) if assignments else None


def latest_result(assignment):
    results = list(assignment.results.all())
    return max(results, key=lambda r: r.result_id) if results else None


def ticket_progress(ticket):
    if ticket.status == IssueTicket.Status.REJECTED:
        return "rejected"
    if ticket.status == IssueTicket.Status.SUBMITTED:
        return "pending_review"
    if ticket.resolved_at:
        return "completed"
    assignment = latest_assignment(ticket)
    if assignment is None:
        return "awaiting_assignment"
    result = latest_result(assignment)
    if result is None:
        return "in_progress"
    return {
        MaintResult.Status.PENDING: "result_submitted",
        MaintResult.Status.NEED_MORE: "need_more",
        MaintResult.Status.APPROVED: "result_approved",
    }[result.status]


def validate_photos(files):
    if len(files) > MAX_PHOTOS:
        raise ValidationError({"photos": f"最多上傳 {MAX_PHOTOS} 張圖片"})
    for f in files:
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in ALLOWED_PHOTO_EXTS:
            raise ValidationError({"photos": f"不支援的檔案格式：{f.name}（僅接受 jpg / jpeg / png / gif / webp）"})
        if f.size > MAX_PHOTO_SIZE:
            raise ValidationError({"photos": f"檔案過大：{f.name}（上限 10 MB）"})


def save_photos(files, folder, saved_names):
    """儲存上傳的圖片並回傳 URL 清單；saved_names 收集已存檔名，供交易失敗時清除。"""
    urls = []
    for f in files:
        ext = os.path.splitext(f.name)[1].lower()
        name = default_storage.save(f"{folder}/{uuid.uuid4().hex}{ext}", f)
        saved_names.append(name)
        urls.append(default_storage.url(name))
    return urls


def delete_saved(saved_names):
    for name in saved_names:
        try:
            default_storage.delete(name)
        except OSError:
            pass


def current_adopters(tree_id):
    """目前認養該樹的使用者（認養關係尚未結束）。"""
    adoptions = Adoption.objects.filter(application__tree_id=tree_id, released_at__isnull=True).select_related(
        "application__user"
    )
    return [a.application.user for a in adoptions]


def eligible_assignee_error(ticket, user):
    """回傳不可分派的原因；可分派則回傳 None。處理人員須為維護人員或該樹目前的認養人。"""
    if not user.is_active:
        return "該使用者帳號已停用"
    if user.role == User.Role.WORKER:
        if not Worker.objects.filter(user=user).exists():
            return "該維護人員尚未建立維護人員資料（WORKER）"
        return None
    if any(u.user_id == user.user_id for u in current_adopters(ticket.tree_id)):
        return None
    return "處理人員須為維護人員，或該路樹目前的認養人"


def open_assignment_count_map(user_ids):
    """各人員目前手上未結案的分派數（僅計算各案件最新一次分派）。"""
    tickets = IssueTicket.objects.filter(
        status=IssueTicket.Status.ACCEPTED, resolved_at__isnull=True, assignments__assignee_id__in=user_ids
    ).prefetch_related("assignments")
    counts = {uid: 0 for uid in user_ids}
    for t in tickets.distinct():
        a = latest_assignment(t)
        if a and a.assignee_id in counts:
            counts[a.assignee_id] += 1
    return counts


def workers_covering(zipcode):
    return (
        User.objects.filter(
            role=User.Role.WORKER,
            account_status=User.AccountStatus.ACTIVE,
            worker_profile__areas__zipcode_id=zipcode,
        )
        .select_related("worker_profile")
        .distinct()
        .order_by("user_id")
    )

