"""ZIPCODE / SPECIES_TRAIT / TREES（見資料字典）。"""

from django.db import models
from django.db.models import Q


class Zipcode(models.Model):
    """郵遞區號與行政區對照；由 TREES 拆出以消除 zipcode → borough 遞移相依。"""

    zipcode = models.CharField("郵遞區號", max_length=5, primary_key=True)
    borough = models.CharField("所屬行政區", max_length=20)

    class Meta:
        db_table = "zipcode"
        verbose_name = "郵遞區號"
        verbose_name_plural = "郵遞區號"
        ordering = ["zipcode"]

    def __str__(self):
        return f"{self.zipcode} ({self.borough})"


class SpeciesTrait(models.Model):
    class RootAggressiveness(models.TextChoices):
        LOW = "low", "低"
        MEDIUM = "medium", "中"
        HIGH = "high", "高"

    spc_common = models.CharField("樹種常用名稱", max_length=60, primary_key=True)
    mature_height = models.DecimalField("成樹高度（公尺）", max_digits=5, decimal_places=1, null=True, blank=True)
    root_aggressiveness = models.CharField(
        "根系侵略性", max_length=10, choices=RootAggressiveness.choices, null=True, blank=True
    )
    near_wire_ok = models.BooleanField("適合種植於電線下方", default=False)

    class Meta:
        db_table = "species_trait"
        verbose_name = "樹種特性"
        verbose_name_plural = "樹種特性"
        ordering = ["spc_common"]
        constraints = [
            models.CheckConstraint(
                condition=Q(root_aggressiveness__isnull=True) | Q(root_aggressiveness__in=["low", "medium", "high"]),
                name="species_root_aggressiveness_valid",
            ),
        ]

    def __str__(self):
        return self.spc_common


class Tree(models.Model):
    """路樹；採軟刪除（is_active = FALSE 表示已移除）。"""

    class Status(models.TextChoices):
        ALIVE = "Alive", "存活"
        STUMP = "Stump", "樹樁"
        DEAD = "Dead", "死亡"

    class Health(models.TextChoices):
        GOOD = "Good", "良好"
        FAIR = "Fair", "普通"
        POOR = "Poor", "不佳"

    # 路樹編號沿用原始資料集的 tree_id，不自動遞增
    tree_id = models.IntegerField("路樹編號", primary_key=True)
    species = models.ForeignKey(
        SpeciesTrait,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="spc_common",
        related_name="trees",
        verbose_name="樹種",
    )
    zipcode = models.ForeignKey(
        Zipcode, on_delete=models.PROTECT, db_column="zipcode", related_name="trees", verbose_name="郵遞區號"
    )
    address = models.CharField("地址", max_length=150)
    latitude = models.DecimalField("緯度", max_digits=9, decimal_places=6)
    longitude = models.DecimalField("經度", max_digits=9, decimal_places=6)
    status = models.CharField("樹木狀態", max_length=10, choices=Status.choices, default=Status.ALIVE)
    health = models.CharField("健康程度", max_length=10, choices=Health.choices, null=True, blank=True)
    root_stone = models.BooleanField("根部受鋪面或石塊限制", default=False)
    trunk_wire = models.BooleanField("樹幹受電線或繩索纏繞", default=False)
    brch_light = models.BooleanField("枝條碰觸路燈", default=False)
    brch_shoe = models.BooleanField("枝條纏有鞋子等異物", default=False)
    adoption_open = models.BooleanField("開放認養", default=True)
    is_active = models.BooleanField("仍在使用", default=True)
    removed_at = models.DateTimeField("停用時間", null=True, blank=True)

    class Meta:
        db_table = "trees"
        verbose_name = "路樹"
        verbose_name_plural = "路樹"
        ordering = ["tree_id"]
        indexes = [models.Index(fields=["latitude", "longitude"], name="trees_lat_lng_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=["Alive", "Stump", "Dead"]), name="trees_status_valid"),
            models.CheckConstraint(
                condition=Q(health__isnull=True) | Q(health__in=["Good", "Fair", "Poor"]), name="trees_health_valid"
            ),
        ]

    def __str__(self):
        return f"#{self.tree_id} {self.address}"
