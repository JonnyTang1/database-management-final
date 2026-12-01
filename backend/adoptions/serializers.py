"""認養相關的輸入驗證與輸出格式。

輸出欄位與前端 frontend/src/api/types.ts 的 AdoptionApplication、Adoption、CareLog、
Violation、Suspension、AdopterSummary 一一對應：欄位名稱沿用資料表欄位，另附
`*_name`、`tree_address` 等顯示用欄位。
"""

from rest_framework import serializers

from core.api import PhotoUrlsField, StrictInputSerializer


# ---------------------------------------------------------------- 輸入

class ApplicationCreateSerializer(StrictInputSerializer):
    tree_id = serializers.IntegerField()


class ReviewSerializer(StrictInputSerializer):
    status = serializers.ChoiceField(choices=["approved", "rejected"], error_messages={
        "invalid_choice": "審核結果只能是 approved 或 rejected。",
    })
    review_note = serializers.CharField(required=False, allow_blank=True, allow_null=True, trim_whitespace=True)


class CareLogCreateSerializer(StrictInputSerializer):
    application_id = serializers.IntegerField()
    work_date = serializers.DateField()
    content = serializers.CharField(trim_whitespace=True)
    note = serializers.CharField(required=False, allow_blank=True, allow_null=True, trim_whitespace=True)
    photo_urls = PhotoUrlsField()


class CareLogReviewSerializer(StrictInputSerializer):
    status = serializers.ChoiceField(choices=["approved", "rejected"], error_messages={
        "invalid_choice": "審核結果只能是 approved 或 rejected。",
    })
    points_earned = serializers.IntegerField(required=False, default=0, min_value=0)


class ViolationCreateSerializer(StrictInputSerializer):
    application_id = serializers.IntegerField()
    ticket_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    reason = serializers.CharField(trim_whitespace=True)
    points_deducted = serializers.IntegerField(min_value=1, error_messages={"min_value": "扣除積分必須大於 0。"})


class SuspensionLiftSerializer(StrictInputSerializer):
    reason = serializers.CharField(trim_whitespace=True, max_length=500, error_messages={
        "blank": "請說明復權原因。", "required": "請說明復權原因。",
    })


class SuspensionCreateSerializer(StrictInputSerializer):
    user_id = serializers.IntegerField()
    reason = serializers.CharField(trim_whitespace=True)
    # 空陣列表示終止該使用者名下全部進行中的認養
    application_ids = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)


# ---------------------------------------------------------------- 輸出

def _name(user):
    return user.name if user is not None else None


def tree_fields(tree):
    return {
        "tree_id": tree.tree_id,
        "tree_address": tree.address,
        "tree_zipcode": tree.zipcode_id,
        "tree_spc_common": tree.species_id,
    }


def application_data(app):
    data = {
        "application_id": app.application_id,
        "user_id": app.user_id,
        "user_name": app.user.name,
        **tree_fields(app.tree),
        "applied_at": app.applied_at,
        "status": app.status,
        "reviewed_by": app.reviewed_by_id,
        "reviewed_by_name": _name(app.reviewed_by),
        "reviewed_at": app.reviewed_at,
        "review_note": app.review_note,
    }
    # selectors.applications_with_applicant_stats 的彙總欄位（有才附上）
    if hasattr(app, "applicant_current_adoptions"):
        data.update({
            "applicant_current_adoptions": app.applicant_current_adoptions,
            "applicant_total_points": app.applicant_points_earned - app.applicant_points_deducted,
            "applicant_violation_count": app.applicant_violation_count,
            # 目前是否停權中；已復權的停權只計入 applicant_suspension_count
            "applicant_suspended": app.applicant_suspended,
            "applicant_suspension_count": app.applicant_suspension_count,
        })
    return data


def adoption_data(adoption):
    app = adoption.application
    earned, deducted = adoption.stat_points_earned, adoption.stat_points_deducted
    return {
        "application_id": adoption.application_id,
        "user_id": app.user_id,
        "user_name": app.user.name,
        **tree_fields(app.tree),
        "adopted_at": adoption.adopted_at,
        "released_at": adoption.released_at,
        "end_reason": adoption.end_reason,
        "suspension_id": adoption.suspension_id,
        "points_earned": earned,
        "points_deducted": deducted,
        "net_points": earned - deducted,
        "log_count": adoption.stat_log_count,
        "violation_count": adoption.stat_violation_count,
        "last_log_date": adoption.stat_last_log_date,
    }


def care_log_data(log, photos):
    app = log.adoption.application
    return {
        "log_id": log.log_id,
        "application_id": log.adoption_id,
        "tree_id": app.tree_id,
        "tree_address": app.tree.address,
        "user_id": app.user_id,
        "user_name": app.user.name,
        "work_date": log.work_date,
        "content": log.content,
        "note": log.note,
        "submitted_at": log.submitted_at,
        "status": log.status,
        "reviewed_by": log.reviewed_by_id,
        "reviewed_by_name": _name(log.reviewed_by),
        "reviewed_at": log.reviewed_at,
        "points_earned": log.points_earned,
        "photos": photos,
    }


def violation_data(violation):
    app = violation.adoption.application
    return {
        "violation_id": violation.violation_id,
        "application_id": violation.adoption_id,
        "tree_id": app.tree_id,
        "tree_address": app.tree.address,
        "user_id": app.user_id,
        "user_name": app.user.name,
        "ticket_id": violation.ticket_id,
        "reason": violation.reason,
        "points_deducted": violation.points_deducted,
        "recorded_by": violation.recorded_by_id,
        "recorded_by_name": violation.recorded_by.name,
        "recorded_at": violation.recorded_at,
    }


def suspension_data(suspension, terminated):
    return {
        "suspension_id": suspension.suspension_id,
        "user_id": suspension.user_id,
        "user_name": suspension.user.name,
        "reason": suspension.reason,
        "suspended_by": suspension.suspended_by_id,
        "suspended_by_name": suspension.suspended_by.name,
        "suspended_at": suspension.suspended_at,
        "terminated_applications": terminated,
        # 復權紀錄；NULL 表示仍在停權中
        "is_active": suspension.lifted_at is None,
        "lifted_at": suspension.lifted_at,
        "lifted_by": suspension.lifted_by_id,
        "lifted_by_name": _name(suspension.lifted_by),
        "lift_reason": suspension.lift_reason,
    }


def adopter_data(user):
    return {
        "user_id": user.user_id,
        "user_name": user.name,
        "email": user.email,
        "current_adoptions": user.s_current_adoptions,
        "total_points": user.s_total_points,
        "violation_count": user.s_violation_count,
        "points_deducted": user.s_points_deducted,
        "last_violation_at": user.s_last_violation_at,
        "suspended": user.s_suspended,
        "suspension_count": user.s_suspension_count,
    }
