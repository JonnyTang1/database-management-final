"""ADOPTION_APPLICATION / SUSPENSION / ADOPTION / CARE_LOG / LOG_PHOTO / VIOLATION（見資料字典）。"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class AdoptionApplication(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "審核中"
        APPROVED = "approved", "核准"
        REJECTED = "rejected", "駁回"

    application_id = models.AutoField("申請編號", primary_key=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="user_id",
        related_name="adoption_applications",
        verbose_name="申請人",
    )
    tree = models.ForeignKey(
        "trees.Tree",
        on_delete=models.PROTECT,
        db_column="tree_id",
        related_name="adoption_applications",
        verbose_name="路樹",
    )
    applied_at = models.DateTimeField("申請時間", default=timezone.now)
    status = models.CharField("審核結果", max_length=10, choices=Status.choices, default=Status.SUBMITTED)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="reviewed_by",
        related_name="reviewed_applications",
        verbose_name="審核的管理員",
    )
    reviewed_at = models.DateTimeField("審核時間", null=True, blank=True)
    review_note = models.TextField("審核說明", null=True, blank=True)

    class Meta:
        db_table = "adoption_application"
        verbose_name = "認養申請"
        verbose_name_plural = "認養申請"
        ordering = ["-applied_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["submitted", "approved", "rejected"]), name="application_status_valid"
            ),
        ]

    def __str__(self):
        return f"申請 #{self.application_id}（路樹 #{self.tree_id}）"


class Suspension(models.Model):
    """管理員因違規過多而終止認養資格的紀錄；一筆可終止多筆認養。

    停權期間不得提出或被核准新的認養申請；管理員復權後（lifted_at 有值）恢復申請資格，
    原紀錄與已終止的認養都保留，不會恢復。
    """

    suspension_id = models.AutoField("停權編號", primary_key=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="user_id",
        related_name="suspensions",
        verbose_name="被停權的認養人",
    )
    reason = models.TextField("停權原因")
    suspended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="suspended_by",
        related_name="suspensions_made",
        verbose_name="執行停權的管理員",
    )
    suspended_at = models.DateTimeField("停權時間", default=timezone.now)
    # 復權紀錄；NULL 表示仍在停權中
    lifted_at = models.DateTimeField("復權時間", null=True, blank=True)
    lifted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="lifted_by",
        related_name="suspensions_lifted",
        verbose_name="執行復權的管理員",
    )
    lift_reason = models.TextField("復權原因", null=True, blank=True)

    class Meta:
        db_table = "suspension"
        verbose_name = "停權紀錄"
        verbose_name_plural = "停權紀錄"
        ordering = ["-suspended_at"]
        constraints = [
            # 復權的三個欄位必須同時有值或同時為 NULL
            models.CheckConstraint(
                condition=Q(lifted_at__isnull=True, lifted_by__isnull=True, lift_reason__isnull=True)
                | Q(lifted_at__isnull=False, lifted_by__isnull=False, lift_reason__isnull=False),
                name="suspension_lift_record_complete",
            ),
            models.CheckConstraint(
                condition=Q(lifted_at__isnull=True) | Q(lifted_at__gte=models.F("suspended_at")),
                name="suspension_lifted_after_suspended",
            ),
        ]

    @property
    def is_active(self):
        return self.lifted_at is None

    def __str__(self):
        return f"停權 #{self.suspension_id}"


class Adoption(models.Model):
    """核准後成立的認養關係，以對應的申請編號識別。"""

    class EndReason(models.TextChoices):
        VOLUNTARY = "voluntary", "自願結束"
        SUSPENDED = "suspended", "停權"
        TREE_REMOVED = "tree_removed", "路樹移除"

    application = models.OneToOneField(
        AdoptionApplication,
        on_delete=models.PROTECT,
        primary_key=True,
        db_column="application_id",
        related_name="adoption",
        verbose_name="核准申請",
    )
    adopted_at = models.DateTimeField("認養開始時間", default=timezone.now)
    released_at = models.DateTimeField("認養結束時間", null=True, blank=True)
    end_reason = models.CharField("結束原因", max_length=20, choices=EndReason.choices, null=True, blank=True)
    suspension = models.ForeignKey(
        Suspension,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="suspension_id",
        related_name="terminated_adoptions",
        verbose_name="停權紀錄",
    )

    class Meta:
        db_table = "adoption"
        verbose_name = "認養關係"
        verbose_name_plural = "認養關係"
        constraints = [
            models.CheckConstraint(
                condition=Q(end_reason__isnull=True) | Q(end_reason__in=["voluntary", "suspended", "tree_removed"]),
                name="adoption_end_reason_valid",
            ),
            # 結束時間與結束原因必須同時有值或同時為 NULL
            models.CheckConstraint(
                condition=Q(released_at__isnull=True, end_reason__isnull=True)
                | Q(released_at__isnull=False, end_reason__isnull=False),
                name="adoption_release_has_reason",
            ),
            # 只有因停權結束時才參照 SUSPENSION
            models.CheckConstraint(
                condition=Q(end_reason="suspended", suspension__isnull=False)
                | (~Q(end_reason="suspended") & Q(suspension__isnull=True)),
                name="adoption_suspension_matches_reason",
            ),
        ]

    def __str__(self):
        return f"認養 #{self.application_id}"

    @property
    def is_current(self):
        return self.released_at is None


class CareLog(models.Model):
    """認養人定期提交的維護日誌與審核積分。"""

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "審核中"
        APPROVED = "approved", "通過"
        REJECTED = "rejected", "駁回"

    log_id = models.AutoField("日誌編號", primary_key=True)
    adoption = models.ForeignKey(
        Adoption,
        on_delete=models.PROTECT,
        db_column="application_id",
        related_name="care_logs",
        verbose_name="認養關係",
    )
    work_date = models.DateField("維護日期")
    content = models.TextField("工作內容")
    note = models.TextField("備註", null=True, blank=True)
    submitted_at = models.DateTimeField("提交時間", default=timezone.now)
    status = models.CharField("審核結果", max_length=10, choices=Status.choices, default=Status.SUBMITTED)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="reviewed_by",
        related_name="reviewed_care_logs",
        verbose_name="審核的管理員",
    )
    reviewed_at = models.DateTimeField("審核時間", null=True, blank=True)
    points_earned = models.IntegerField("獲得積分", default=0)

    class Meta:
        db_table = "care_log"
        verbose_name = "維護日誌"
        verbose_name_plural = "維護日誌"
        ordering = ["-submitted_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["submitted", "approved", "rejected"]), name="care_log_status_valid"
            ),
            models.CheckConstraint(condition=Q(points_earned__gte=0), name="care_log_points_non_negative"),
        ]

    def __str__(self):
        return f"日誌 #{self.log_id}"


class LogPhoto(models.Model):
    """維護日誌所附圖片；主鍵 (log_id, photo_url)。"""

    pk = models.CompositePrimaryKey("log", "photo_url")
    log = models.ForeignKey(
        CareLog, on_delete=models.CASCADE, db_column="log_id", related_name="photos", verbose_name="維護日誌"
    )
    photo_url = models.CharField("圖片儲存路徑", max_length=255)

    class Meta:
        db_table = "log_photo"
        verbose_name = "日誌照片"
        verbose_name_plural = "日誌照片"


class Violation(models.Model):
    """認養人違規與扣分紀錄。"""

    violation_id = models.AutoField("違規編號", primary_key=True)
    adoption = models.ForeignKey(
        Adoption,
        on_delete=models.PROTECT,
        db_column="application_id",
        related_name="violations",
        verbose_name="認養關係",
    )
    # 因疏於維護造成的問題案件；未提交日誌時為 NULL
    ticket = models.ForeignKey(
        "tickets.IssueTicket",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="ticket_id",
        related_name="violations",
        verbose_name="問題案件",
    )
    reason = models.TextField("違規原因")
    points_deducted = models.IntegerField("扣除積分")
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="recorded_by",
        related_name="recorded_violations",
        verbose_name="記錄的管理員",
    )
    recorded_at = models.DateTimeField("記錄時間", default=timezone.now)

    class Meta:
        db_table = "violation"
        verbose_name = "違規紀錄"
        verbose_name_plural = "違規紀錄"
        ordering = ["-recorded_at"]
        constraints = [
            models.CheckConstraint(condition=Q(points_deducted__gt=0), name="violation_points_positive"),
        ]

    def __str__(self):
        return f"違規 #{self.violation_id}"
