"""ISSUE_TICKET / TICKET_PHOTO / ASSIGNMENT / MAINT_RESULT / RESULT_PHOTO（見資料字典）。"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class IssueTicket(models.Model):
    """使用者回報或管理員建立的定期維護案件；每筆案件對應一棵路樹。"""

    class TicketType(models.TextChoices):
        REPORT = "report", "一般回報"
        SCHEDULED = "scheduled", "定期維護"

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "已提出"
        ACCEPTED = "accepted", "已受理"
        REJECTED = "rejected", "不受理"
        # 回報人或管理員在結案前取消；取消者、時間與原因記在 cancelled_* 欄位
        CANCELLED = "cancelled", "已取消"

    ticket_id = models.AutoField("案件編號", primary_key=True)
    tree = models.ForeignKey(
        "trees.Tree", on_delete=models.PROTECT, db_column="tree_id", related_name="tickets", verbose_name="路樹"
    )
    ticket_type = models.CharField("案件類型", max_length=10, choices=TicketType.choices, default=TicketType.REPORT)
    issue_type = models.CharField("問題類型", max_length=30)
    description = models.TextField("問題概述", null=True, blank=True)
    # NULL 表示匿名回報或定期維護
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="reporter_id",
        related_name="reported_tickets",
        verbose_name="回報人",
    )
    created_at = models.DateTimeField("提出時間", default=timezone.now)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="accepted_by",
        related_name="accepted_tickets",
        verbose_name="受理管理員",
    )
    accepted_at = models.DateTimeField("受理時間", null=True, blank=True)
    status = models.CharField("處理狀態", max_length=12, choices=Status.choices, default=Status.SUBMITTED)
    resolved_at = models.DateTimeField("確認完成時間", null=True, blank=True)
    # 取消紀錄；只有 status = cancelled 時有值
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="cancelled_by",
        related_name="cancelled_tickets",
        verbose_name="取消者",
    )
    cancelled_at = models.DateTimeField("取消時間", null=True, blank=True)
    cancel_reason = models.TextField("取消原因", null=True, blank=True)

    class Meta:
        db_table = "issue_ticket"
        verbose_name = "問題案件"
        verbose_name_plural = "問題案件"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(ticket_type__in=["report", "scheduled"]), name="ticket_type_valid"
            ),
            models.CheckConstraint(
                condition=Q(status__in=["submitted", "accepted", "rejected", "cancelled"]),
                name="ticket_status_valid",
            ),
            # 取消紀錄三個欄位必須與 cancelled 狀態同時存在
            models.CheckConstraint(
                condition=(
                    Q(status="cancelled", cancelled_by__isnull=False, cancelled_at__isnull=False,
                      cancel_reason__isnull=False)
                    | (~Q(status="cancelled") & Q(cancelled_by__isnull=True, cancelled_at__isnull=True,
                                                  cancel_reason__isnull=True))
                ),
                name="ticket_cancel_record_matches_status",
            ),
            # 已結案的案件不會是取消狀態
            models.CheckConstraint(
                condition=~Q(status="cancelled", resolved_at__isnull=False), name="ticket_cancelled_not_resolved"
            ),
        ]

    def __str__(self):
        return f"案件 #{self.ticket_id}（{self.issue_type}）"


class TicketPhoto(models.Model):
    """回報時上傳的圖片（多值屬性）；主鍵 (ticket_id, photo_url)。"""

    pk = models.CompositePrimaryKey("ticket", "photo_url")
    ticket = models.ForeignKey(
        IssueTicket, on_delete=models.CASCADE, db_column="ticket_id", related_name="photos", verbose_name="案件"
    )
    photo_url = models.CharField("圖片儲存路徑", max_length=255)

    class Meta:
        db_table = "ticket_photo"
        verbose_name = "案件照片"
        verbose_name_plural = "案件照片"


class Assignment(models.Model):
    """管理員對案件指定處理人員與期限的紀錄；一案件可多次分派。"""

    assignment_id = models.AutoField("分派編號", primary_key=True)
    ticket = models.ForeignKey(
        IssueTicket, on_delete=models.PROTECT, db_column="ticket_id", related_name="assignments", verbose_name="案件"
    )
    # 處理人員可為認養人或維護人員，因此參照 USERS 而非 WORKER
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="assignee_id",
        related_name="assignments",
        verbose_name="處理人員",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="assigned_by",
        related_name="assignments_made",
        verbose_name="分派的管理員",
    )
    assigned_at = models.DateTimeField("分派時間", default=timezone.now)
    due_date = models.DateField("指定完成期限")

    class Meta:
        db_table = "assignment"
        verbose_name = "案件分派"
        verbose_name_plural = "案件分派"
        ordering = ["-assigned_at"]

    def __str__(self):
        return f"分派 #{self.assignment_id}（案件 #{self.ticket_id}）"


class MaintResult(models.Model):
    """處理人員上傳的維護結果與管理員檢查紀錄；可因補件而有多筆。"""

    class Status(models.TextChoices):
        PENDING = "pending", "待檢查"
        APPROVED = "approved", "通過"
        NEED_MORE = "need_more", "需補件"

    result_id = models.AutoField("結果編號", primary_key=True)
    assignment = models.ForeignKey(
        Assignment, on_delete=models.PROTECT, db_column="assignment_id", related_name="results", verbose_name="分派"
    )
    work_date = models.DateField("維護日期")
    content = models.TextField("處理內容")
    note = models.TextField("備註", null=True, blank=True)
    submitted_at = models.DateTimeField("上傳時間", default=timezone.now)
    # 資料字典標示為 NOT NULL，但 status = pending（尚未審核）時沒有審核時間，故允許 NULL
    reviewed_at = models.DateTimeField("審核時間", null=True, blank=True)
    status = models.CharField("檢查結果", max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="reviewed_by",
        related_name="reviewed_results",
        verbose_name="檢查的管理員",
    )
    review_comment = models.TextField("檢查意見或補件要求", null=True, blank=True)

    class Meta:
        db_table = "maint_result"
        verbose_name = "維護結果"
        verbose_name_plural = "維護結果"
        ordering = ["-submitted_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["pending", "approved", "need_more"]), name="maint_result_status_valid"
            ),
        ]

    def __str__(self):
        return f"結果 #{self.result_id}（分派 #{self.assignment_id}）"


class ResultPhoto(models.Model):
    """維護完成後上傳的圖片；主鍵 (result_id, photo_url)。"""

    pk = models.CompositePrimaryKey("result", "photo_url")
    result = models.ForeignKey(
        MaintResult, on_delete=models.CASCADE, db_column="result_id", related_name="photos", verbose_name="維護結果"
    )
    photo_url = models.CharField("圖片儲存路徑", max_length=255)

    class Meta:
        db_table = "result_photo"
        verbose_name = "結果照片"
        verbose_name_plural = "結果照片"
