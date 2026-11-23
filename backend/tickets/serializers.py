from django.utils import timezone
from rest_framework import serializers

from accounts.models import User
from trees.models import Tree

from .models import Assignment, IssueTicket, MaintResult
from .services import PROGRESS_LABELS, latest_assignment, ticket_progress


# ---------------------------------------------------------------- 輸出
class UserBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["user_id", "name", "role"]


class TreeBriefSerializer(serializers.ModelSerializer):
    spc_common = serializers.CharField(source="species_id", allow_null=True)
    zipcode = serializers.CharField(source="zipcode_id")

    class Meta:
        model = Tree
        fields = ["tree_id", "spc_common", "zipcode", "address", "latitude", "longitude", "is_active"]


def _photo_urls(obj):
    return [p.photo_url for p in obj.photos.all()]


class ResultSerializer(serializers.ModelSerializer):
    photos = serializers.SerializerMethodField()
    reviewed_by = UserBriefSerializer(allow_null=True)

    class Meta:
        model = MaintResult
        fields = [
            "result_id",
            "assignment_id",
            "work_date",
            "content",
            "note",
            "submitted_at",
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_comment",
            "photos",
        ]

    def get_photos(self, obj):
        return _photo_urls(obj)


class PublicResultSerializer(ResultSerializer):
    """給回報人看的維護結果：僅處理說明與圖片，不含審核資訊。"""

    class Meta(ResultSerializer.Meta):
        fields = ["result_id", "work_date", "content", "note", "submitted_at", "photos"]


class AssignmentSerializer(serializers.ModelSerializer):
    assignee = UserBriefSerializer()
    assigned_by = UserBriefSerializer()
    results = serializers.SerializerMethodField()

    class Meta:
        model = Assignment
        fields = ["assignment_id", "ticket_id", "assignee", "assigned_by", "assigned_at", "due_date", "results"]

    def get_results(self, obj):
        results = sorted(obj.results.all(), key=lambda r: r.result_id)
        return ResultSerializer(results, many=True).data


class TicketSerializer(serializers.ModelSerializer):
    """案件列表 / 基本資料。reporter 只有管理員看得到（context include_reporter）。"""

    tree = TreeBriefSerializer()
    is_anonymous = serializers.SerializerMethodField()
    accepted_by = UserBriefSerializer(allow_null=True)
    progress = serializers.SerializerMethodField()
    progress_label = serializers.SerializerMethodField()
    photos = serializers.SerializerMethodField()

    class Meta:
        model = IssueTicket
        fields = [
            "ticket_id",
            "tree",
            "ticket_type",
            "issue_type",
            "description",
            "is_anonymous",
            "reporter",
            "created_at",
            "status",
            "accepted_by",
            "accepted_at",
            "resolved_at",
            "progress",
            "progress_label",
            "photos",
        ]

    def get_fields(self):
        fields = super().get_fields()
        if self.context.get("include_reporter"):
            fields["reporter"] = UserBriefSerializer(allow_null=True)
        else:
            fields.pop("reporter")
            if not self.context.get("include_admin_info"):
                fields.pop("accepted_by")
        return fields

    def get_is_anonymous(self, obj):
        return obj.ticket_type == IssueTicket.TicketType.REPORT and obj.reporter_id is None

    def get_progress(self, obj):
        return ticket_progress(obj)

    def get_progress_label(self, obj):
        return PROGRESS_LABELS[ticket_progress(obj)]

    def get_photos(self, obj):
        return _photo_urls(obj)


class TicketDetailSerializer(TicketSerializer):
    """管理員 / 處理人員看的完整案件：含所有分派與維護結果。"""

    assignments = serializers.SerializerMethodField()

    class Meta(TicketSerializer.Meta):
        fields = TicketSerializer.Meta.fields + ["assignments"]

    def get_assignments(self, obj):
        assignments = sorted(obj.assignments.all(), key=lambda a: a.assignment_id)
        return AssignmentSerializer(assignments, many=True).data


class ReporterTicketSerializer(TicketSerializer):
    """回報人看的案件：處理進度 + 已通過的維護結果（處理說明、圖片）。"""

    results = serializers.SerializerMethodField()

    class Meta(TicketSerializer.Meta):
        fields = TicketSerializer.Meta.fields + ["results"]

    def get_results(self, obj):
        approved = [
            r for a in obj.assignments.all() for r in a.results.all() if r.status == MaintResult.Status.APPROVED
        ]
        approved.sort(key=lambda r: r.result_id)
        return PublicResultSerializer(approved, many=True).data


class MyAssignmentSerializer(serializers.ModelSerializer):
    """處理人員看的分派：案件、路樹、回報內容與圖片、期限、自己上傳過的結果。"""

    ticket = serializers.SerializerMethodField()
    assigned_by = UserBriefSerializer()
    is_current = serializers.SerializerMethodField()
    results = serializers.SerializerMethodField()

    class Meta:
        model = Assignment
        fields = ["assignment_id", "ticket", "assigned_by", "assigned_at", "due_date", "is_current", "results"]

    def get_ticket(self, obj):
        return TicketSerializer(obj.ticket, context={"include_admin_info": True}).data

    def get_is_current(self, obj):
        t = obj.ticket
        latest = latest_assignment(t)
        return (
            t.status == IssueTicket.Status.ACCEPTED
            and t.resolved_at is None
            and latest is not None
            and latest.assignment_id == obj.assignment_id
        )

    def get_results(self, obj):
        return ResultSerializer(sorted(obj.results.all(), key=lambda r: r.result_id), many=True).data


class ResultWithContextSerializer(ResultSerializer):
    """管理員檢查用：附帶案件與分派資訊。"""

    ticket_id = serializers.IntegerField(source="assignment.ticket_id")
    tree_id = serializers.IntegerField(source="assignment.ticket.tree_id")
    issue_type = serializers.CharField(source="assignment.ticket.issue_type")
    assignee = UserBriefSerializer(source="assignment.assignee")
    due_date = serializers.DateField(source="assignment.due_date")

    class Meta(ResultSerializer.Meta):
        fields = ["ticket_id", "tree_id", "issue_type", "assignee", "due_date"] + ResultSerializer.Meta.fields


# ---------------------------------------------------------------- 輸入
class TicketCreateSerializer(serializers.Serializer):
    tree_id = serializers.IntegerField()
    issue_type = serializers.CharField(max_length=30)
    description = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    is_anonymous = serializers.BooleanField(required=False, default=False)

    def validate_tree_id(self, value):
        tree = Tree.objects.filter(pk=value).first()
        if tree is None:
            raise serializers.ValidationError("路樹不存在")
        if not tree.is_active:
            raise serializers.ValidationError("此路樹已移除，無法回報")
        return value


class ScheduledCreateSerializer(serializers.Serializer):
    tree_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=500)
    issue_type = serializers.CharField(max_length=30, required=False, default="定期維護")
    description = serializers.CharField(required=False, allow_blank=True, allow_null=True)

    def validate_tree_ids(self, value):
        ids = list(dict.fromkeys(value))
        found = dict(Tree.objects.filter(pk__in=ids).values_list("tree_id", "is_active"))
        missing = [i for i in ids if i not in found]
        if missing:
            raise serializers.ValidationError(f"路樹不存在：{missing}")
        removed = [i for i in ids if not found[i]]
        if removed:
            raise serializers.ValidationError(f"路樹已移除：{removed}")
        return ids


class TicketReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["accept", "reject"])


class AssignmentCreateSerializer(serializers.Serializer):
    assignee_id = serializers.IntegerField()
    due_date = serializers.DateField()

    def validate_due_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("完成期限不可早於今天")
        return value


class ResultCreateSerializer(serializers.Serializer):
    work_date = serializers.DateField()
    content = serializers.CharField()
    note = serializers.CharField(required=False, allow_blank=True, allow_null=True)

    def validate_work_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("維護日期不可晚於今天")
        return value


class ResultReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["approved", "need_more"])
    review_comment = serializers.CharField(required=False, allow_blank=True, allow_null=True)

    def validate(self, attrs):
        if attrs["status"] == "need_more" and not (attrs.get("review_comment") or "").strip():
            raise serializers.ValidationError({"review_comment": "要求補件時須填寫檢查意見"})
        return attrs
