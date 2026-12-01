"""案件 / 分派 / 維護結果的輸入驗證與輸出格式。

輸出欄位與前端 frontend/src/api/types.ts 的 Ticket、Assignment、AssignmentTask、MaintResult、
MaintResultReviewItem 一一對應；多值屬性（TICKET_PHOTO / RESULT_PHOTO）展開成字串陣列。
"""

from django.utils import timezone
from rest_framework import serializers

from core.api import PhotoUrlsField, StrictInputSerializer, is_admin

from .models import IssueTicket
from .selectors import is_superseded, latest_result
from .services import cancel_error


def _name(user):
    return user.name if user is not None else None


def _photos(obj):
    return sorted(p.photo_url for p in obj.photos.all())


# ---------------------------------------------------------------- 輸出

def result_data(result):
    return {
        "result_id": result.result_id,
        "assignment_id": result.assignment_id,
        "work_date": result.work_date,
        "content": result.content,
        "note": result.note,
        "submitted_at": result.submitted_at,
        "reviewed_at": result.reviewed_at,
        "status": result.status,
        "reviewed_by": result.reviewed_by_id,
        "reviewed_by_name": _name(result.reviewed_by),
        "review_comment": result.review_comment,
        "photos": _photos(result),
    }


def assignment_data(assignment):
    results = sorted(assignment.results.all(), key=lambda r: r.result_id, reverse=True)
    return {
        "assignment_id": assignment.assignment_id,
        "ticket_id": assignment.ticket_id,
        "assignee_id": assignment.assignee_id,
        "assignee_name": assignment.assignee.name,
        "assignee_role": assignment.assignee.role,
        "assigned_by": assignment.assigned_by_id,
        "assigned_by_name": assignment.assigned_by.name,
        "assigned_at": assignment.assigned_at,
        "due_date": assignment.due_date,
        "results": [result_data(r) for r in results],
    }


def ticket_data(ticket, viewer=None):
    """viewer 不是管理員也不是回報人時，不揭露回報人身分。"""
    tree = ticket.tree
    show_reporter = (
        viewer is None
        or is_admin(viewer)
        or (ticket.reporter_id is not None and ticket.reporter_id == getattr(viewer, "pk", None))
    )
    assignments = sorted(ticket.assignments.all(), key=lambda a: a.assignment_id, reverse=True)
    show_cancel_by = show_reporter or (ticket.cancelled_by_id is not None and ticket.cancelled_by_id != ticket.reporter_id)
    return {
        "ticket_id": ticket.ticket_id,
        "tree_id": ticket.tree_id,
        "tree_address": tree.address,
        "tree_zipcode": tree.zipcode_id,
        "tree_borough": tree.zipcode.borough,
        "tree_spc_common": tree.species_id,
        "ticket_type": ticket.ticket_type,
        "issue_type": ticket.issue_type,
        "description": ticket.description,
        "reporter_id": ticket.reporter_id if show_reporter else None,
        "reporter_name": _name(ticket.reporter) if show_reporter else None,
        "created_at": ticket.created_at,
        "accepted_by": ticket.accepted_by_id,
        "accepted_by_name": _name(ticket.accepted_by),
        "accepted_at": ticket.accepted_at,
        "status": ticket.status,
        "resolved_at": ticket.resolved_at,
        # 取消紀錄；回報人自行取消時，對其他人同樣隱藏身分
        "cancelled_by": ticket.cancelled_by_id if show_cancel_by else None,
        "cancelled_by_name": _name(ticket.cancelled_by) if show_cancel_by else None,
        "cancelled_at": ticket.cancelled_at,
        "cancel_reason": ticket.cancel_reason,
        # 目前登入者能否取消（前端據此顯示按鈕）
        "can_cancel": viewer is not None and cancel_error(ticket, viewer) is None,
        "photos": _photos(ticket),
        "assignments": [assignment_data(a) for a in assignments],
    }


def assignment_task_data(assignment):
    ticket = assignment.ticket
    latest = latest_result(assignment)
    return {
        **assignment_data(assignment),
        "issue_type": ticket.issue_type,
        "description": ticket.description,
        "ticket_type": ticket.ticket_type,
        "tree_id": ticket.tree_id,
        "tree_address": ticket.tree.address,
        "tree_zipcode": ticket.tree.zipcode_id,
        "ticket_photos": _photos(ticket),
        "latest_status": latest.status if latest else None,
        "resolved": ticket.resolved_at is not None,
        # 案件已取消時處理人員不需再處理
        "cancelled": ticket.status == IssueTicket.Status.CANCELLED,
        "cancel_reason": ticket.cancel_reason,
        # 案件已改派給其他人員時為 true，本分派不能再回報結果
        "superseded": is_superseded(assignment),
    }


def result_review_data(result):
    assignment = result.assignment
    ticket = assignment.ticket
    return {
        **result_data(result),
        "ticket_id": ticket.ticket_id,
        "issue_type": ticket.issue_type,
        "tree_id": ticket.tree_id,
        "tree_address": ticket.tree.address,
        "assignee_name": assignment.assignee.name,
        "due_date": assignment.due_date,
    }


# ---------------------------------------------------------------- 輸入

class TicketCreateSerializer(StrictInputSerializer):
    tree_id = serializers.IntegerField()
    issue_type = serializers.CharField(max_length=30, trim_whitespace=True)
    description = serializers.CharField(required=False, allow_blank=True, allow_null=True, trim_whitespace=True)
    photo_urls = PhotoUrlsField()
    # true 時 reporter_id 存 NULL，回報人無法查詢後續進度
    anonymous = serializers.BooleanField(required=False, default=False)


class ScheduledCreateSerializer(StrictInputSerializer):
    tree_id = serializers.IntegerField()
    issue_type = serializers.CharField(max_length=30, required=False, allow_blank=True, default="", trim_whitespace=True)
    description = serializers.CharField(required=False, allow_blank=True, allow_null=True, trim_whitespace=True)


class TicketCancelSerializer(StrictInputSerializer):
    reason = serializers.CharField(max_length=500, trim_whitespace=True, error_messages={
        "blank": "請說明取消原因。", "required": "請說明取消原因。",
    })


class TicketReviewSerializer(StrictInputSerializer):
    action = serializers.ChoiceField(choices=["accept", "reject"], error_messages={
        "invalid_choice": "請選擇受理（accept）或不受理（reject）。",
    })


class AssignmentCreateSerializer(StrictInputSerializer):
    assignee_id = serializers.IntegerField()
    due_date = serializers.DateField()

    def validate_due_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("完成期限不可早於今天。")
        return value


class ResultCreateSerializer(StrictInputSerializer):
    work_date = serializers.DateField()
    content = serializers.CharField(trim_whitespace=True)
    note = serializers.CharField(required=False, allow_blank=True, allow_null=True, trim_whitespace=True)
    photo_urls = PhotoUrlsField()

    def validate_work_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("維護日期不可晚於今天。")
        return value


class ResultReviewSerializer(StrictInputSerializer):
    status = serializers.ChoiceField(choices=["approved", "need_more"], error_messages={
        "invalid_choice": "檢查結果只能是 approved 或 need_more。",
    })
    review_comment = serializers.CharField(required=False, allow_blank=True, allow_null=True, trim_whitespace=True)

    def validate(self, attrs):
        if attrs["status"] == "need_more" and not (attrs.get("review_comment") or "").strip():
            raise serializers.ValidationError({"review_comment": ["要求補件時須填寫檢查意見。"]})
        return attrs
