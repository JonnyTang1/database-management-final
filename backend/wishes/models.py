"""WISH_REQUEST（見資料字典）。"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class WishRequest(models.Model):
    """使用者提出在指定地點種植某樹種的申請。"""

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "審核中"
        APPROVED = "approved", "核准"
        PLANTED = "planted", "已種植"
        REJECTED = "rejected", "駁回"

    wish_id = models.AutoField("許願編號", primary_key=True)
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="requester_id",
        related_name="wishes",
        verbose_name="提出人",
    )
    wished_species = models.ForeignKey(
        "trees.SpeciesTrait",
        on_delete=models.PROTECT,
        db_column="wished_species",
        related_name="wishes",
        verbose_name="希望種植的樹種",
    )
    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="worker_id",
        related_name="planting_wishes",
        verbose_name="負責種植的維護人員",
    )
    # 種植前為 NULL
    new_tree = models.OneToOneField(
        "trees.Tree",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="new_tree_id",
        related_name="wish",
        verbose_name="種植後新增的路樹",
    )
    address = models.CharField("希望種植地址", max_length=150)
    lat = models.DecimalField("緯度", max_digits=9, decimal_places=6)
    lng = models.DecimalField("經度", max_digits=9, decimal_places=6)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="reviewed_by",
        related_name="reviewed_wishes",
        verbose_name="審核的管理員",
    )
    reviewed_at = models.DateTimeField("審核時間", null=True, blank=True)
    status = models.CharField("處理狀態", max_length=10, choices=Status.choices, default=Status.SUBMITTED)
    created_at = models.DateTimeField("提出時間", default=timezone.now)

    class Meta:
        db_table = "wish_request"
        verbose_name = "種樹許願"
        verbose_name_plural = "種樹許願"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["submitted", "approved", "planted", "rejected"]), name="wish_status_valid"
            ),
            # 只有 planted 狀態才會有新路樹
            models.CheckConstraint(
                condition=Q(status="planted") | Q(new_tree__isnull=True), name="wish_new_tree_only_when_planted"
            ),
        ]

    def __str__(self):
        return f"許願 #{self.wish_id}"
