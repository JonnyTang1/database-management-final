"""
路樹維護系統的資料模型。

    District 行政區 ─1:N─ Road 路段 ─1:N─ Tree 路樹 ─N:1─ Species 樹種
                                           │
                               ┌───────────┴───────────┐
                         1:N Inspection 巡查紀錄   1:N MaintenanceTask 維護工單
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("建立時間", auto_now_add=True)
    updated_at = models.DateTimeField("更新時間", auto_now=True)

    class Meta:
        abstract = True


class District(TimeStampedModel):
    """行政區（例如：大安區）。"""

    name = models.CharField("名稱", max_length=50, unique=True)
    code = models.CharField("代碼", max_length=20, unique=True)

    class Meta:
        ordering = ["code"]
        verbose_name = verbose_name_plural = "行政區"

    def __str__(self):
        return self.name


class Road(TimeStampedModel):
    """路段：同一行政區內名稱不可重複。"""

    district = models.ForeignKey(District, on_delete=models.PROTECT, related_name="roads", verbose_name="行政區")
    name = models.CharField("路段名稱", max_length=100)
    length_m = models.PositiveIntegerField("長度（公尺）", null=True, blank=True)

    class Meta:
        ordering = ["district__code", "name"]
        verbose_name = verbose_name_plural = "路段"
        constraints = [models.UniqueConstraint(fields=["district", "name"], name="uniq_road_per_district")]

    def __str__(self):
        return f"{self.district.name} {self.name}"


class Species(TimeStampedModel):
    """樹種。"""

    common_name = models.CharField("中文名稱", max_length=50, unique=True)
    scientific_name = models.CharField("學名", max_length=100, blank=True)
    # 建議的修剪週期，用來推算下次維護日期
    pruning_cycle_months = models.PositiveSmallIntegerField("建議修剪週期（月）", default=12)
    notes = models.TextField("備註", blank=True)

    class Meta:
        ordering = ["common_name"]
        verbose_name = verbose_name_plural = "樹種"

    def __str__(self):
        return self.common_name


class Tree(TimeStampedModel):
    """單一株路樹。"""

    class Health(models.TextChoices):
        NORMAL = "normal", "良好"
        ATTENTION = "attention", "需注意"
        DANGER = "danger", "危險"
        DEAD = "dead", "枯死"

    class Status(models.TextChoices):
        ACTIVE = "active", "存活"
        REMOVED = "removed", "已移除"

    code = models.CharField("樹籍編號", max_length=30, unique=True)
    species = models.ForeignKey(Species, on_delete=models.PROTECT, related_name="trees", verbose_name="樹種")
    road = models.ForeignKey(Road, on_delete=models.PROTECT, related_name="trees", verbose_name="路段")
    latitude = models.DecimalField(
        "緯度", max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        "經度", max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    height_m = models.DecimalField("樹高（公尺）", max_digits=5, decimal_places=2, null=True, blank=True)
    dbh_cm = models.DecimalField("胸高直徑（公分）", max_digits=6, decimal_places=1, null=True, blank=True)
    planted_on = models.DateField("種植日期", null=True, blank=True)
    health = models.CharField("健康狀態", max_length=20, choices=Health.choices, default=Health.NORMAL)
    status = models.CharField("狀態", max_length=20, choices=Status.choices, default=Status.ACTIVE)
    notes = models.TextField("備註", blank=True)

    class Meta:
        ordering = ["code"]
        verbose_name = verbose_name_plural = "路樹"
        indexes = [models.Index(fields=["health"]), models.Index(fields=["status"])]

    def __str__(self):
        return f"{self.code}（{self.species}）"


class Inspection(TimeStampedModel):
    """巡查紀錄：巡查員到現場檢查一株路樹的結果，會同步更新路樹的健康狀態。"""

    tree = models.ForeignKey(Tree, on_delete=models.CASCADE, related_name="inspections", verbose_name="路樹")
    inspector = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="inspections", verbose_name="巡查人員",
    )
    inspected_on = models.DateField("巡查日期")
    health = models.CharField("健康狀態", max_length=20, choices=Tree.Health.choices)
    has_pests = models.BooleanField("病蟲害", default=False)
    is_leaning = models.BooleanField("傾斜", default=False)
    has_broken_branches = models.BooleanField("斷枝", default=False)
    notes = models.TextField("描述", blank=True)

    class Meta:
        ordering = ["-inspected_on", "-id"]
        verbose_name = verbose_name_plural = "巡查紀錄"

    def __str__(self):
        return f"{self.tree.code} @ {self.inspected_on}"


class MaintenanceTask(TimeStampedModel):
    """維護工單。"""

    class Kind(models.TextChoices):
        PRUNING = "pruning", "修剪"
        PEST_CONTROL = "pest_control", "病蟲害防治"
        SUPPORT = "support", "扶正 / 支架"
        FERTILIZE = "fertilize", "施肥"
        REMOVAL = "removal", "移除"
        REPLANT = "replant", "補植"
        OTHER = "other", "其他"

    class Priority(models.IntegerChoices):
        LOW = 1, "低"
        MEDIUM = 2, "中"
        HIGH = 3, "高"
        URGENT = 4, "緊急"

    class Status(models.TextChoices):
        PENDING = "pending", "待處理"
        IN_PROGRESS = "in_progress", "處理中"
        DONE = "done", "已完成"
        CANCELLED = "cancelled", "已取消"

    tree = models.ForeignKey(Tree, on_delete=models.CASCADE, related_name="tasks", verbose_name="路樹")
    inspection = models.ForeignKey(
        Inspection, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="tasks", verbose_name="來源巡查",
    )
    kind = models.CharField("工作類型", max_length=20, choices=Kind.choices)
    priority = models.PositiveSmallIntegerField("優先等級", choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField("狀態", max_length=20, choices=Status.choices, default=Status.PENDING)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="tasks", verbose_name="負責人",
    )
    scheduled_on = models.DateField("預定日期", null=True, blank=True)
    completed_on = models.DateField("完成日期", null=True, blank=True)
    cost = models.DecimalField("費用（元）", max_digits=10, decimal_places=0, null=True, blank=True)
    description = models.TextField("說明", blank=True)

    class Meta:
        ordering = ["status", "-priority", "scheduled_on", "id"]
        verbose_name = verbose_name_plural = "維護工單"
        indexes = [models.Index(fields=["status", "priority"])]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(status="done") | models.Q(completed_on__isnull=False),
                name="done_task_has_completed_on",
            ),
        ]

    def __str__(self):
        return f"#{self.pk} {self.get_kind_display()} - {self.tree.code}"
