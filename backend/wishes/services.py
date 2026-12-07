"""種樹許願的查詢與寫入操作。

對應企畫書功能：
- 1.1.2-6 提出及查詢種樹許願        → create_wish
- 1.1.4-9 審核及分派種樹許願        → review_wish / assign_wish
- 1.1.3-4 執行種植及回報結果        → plant_wish

許願地點沒有 zipcode 欄位（WISH_REQUEST 只存 lat/lng），因此以「距離最近的使用中路樹」
推定所在郵遞區號，供管理員依維護人員的服務範圍（WORKER_AREA）指定執行人員。
"""

from django.db import transaction
from django.db.models import CharField, F, FloatField, Func, OuterRef, Subquery
from django.db.models.functions import Cast
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from accounts.models import User, Worker, WorkerArea
from core.api import BusinessRuleError, get_or_404
from trees.models import SpeciesTrait, Tree, Zipcode

from .models import WishRequest


# ---------------------------------------------------------------- 查詢

def _point(lng, lat):
    """PostgreSQL 的 point(x, y)；x 為經度、y 為緯度。"""
    return Func(Cast(lng, FloatField()), Cast(lat, FloatField()), function="point", output_field=FloatField())


def nearest_zipcode_subquery(lat_ref="lat", lng_ref="lng"):
    """距離 (lat_ref, lng_ref) 最近的使用中路樹的郵遞區號。

    以 point <-> point（平面距離，單位為度）排序，可使用 trees_point_gist 索引做最近鄰搜尋，
    讀到最近的一棵即停止；若改用經緯度差的運算式排序，每次都要掃描整張 TREES。
    """
    distance = Func(
        _point(F("longitude"), F("latitude")), _point(OuterRef(lng_ref), OuterRef(lat_ref)),
        template="(%(expressions)s)", arg_joiner=" <-> ", output_field=FloatField(),
    )
    nearest = Tree.objects.filter(is_active=True).annotate(distance=distance).order_by("distance")
    return Subquery(nearest.values("zipcode_id")[:1], output_field=CharField())


def wishes_queryset():
    return WishRequest.objects.select_related("requester", "worker", "reviewed_by").annotate(
        derived_zipcode=nearest_zipcode_subquery()
    )


def zipcode_of_wish(wish_id):
    return wishes_queryset().filter(pk=wish_id).values_list("derived_zipcode", flat=True).first()


# ---------------------------------------------------------------- 寫入

def create_wish(*, user, wished_species, address, lat, lng):
    if not SpeciesTrait.objects.filter(pk=wished_species).exists():
        raise BusinessRuleError("請選擇希望種植的樹種。")
    # 一律具名：requester 即為登入者
    return WishRequest.objects.create(
        requester=user, wished_species_id=wished_species, address=address, lat=lat, lng=lng
    )


@transaction.atomic
def review_wish(*, admin, wish_id, status):
    wish = get_or_404(WishRequest.objects.select_for_update(), "找不到這筆許願。", pk=wish_id)
    if wish.status != WishRequest.Status.SUBMITTED:
        raise BusinessRuleError("這筆許願已經審核過了。")
    wish.status = status
    wish.reviewed_by = admin
    wish.reviewed_at = timezone.now()
    wish.save(update_fields=["status", "reviewed_by", "reviewed_at"])
    return wish


@transaction.atomic
def assign_wish(*, admin, wish_id, worker_id):
    """指定（或改派）負責種植的維護人員；須在該人員目前的服務範圍內。"""
    wish = get_or_404(WishRequest.objects.select_for_update(), "找不到這筆許願。", pk=wish_id)
    if wish.status != WishRequest.Status.APPROVED:
        raise BusinessRuleError("只有已核准、尚未種植的許願可以指定種植人員。")

    worker = Worker.objects.select_related("user").filter(pk=worker_id).first()
    if worker is None or worker.user.role != User.Role.WORKER:
        raise BusinessRuleError("請選擇一位維護人員。")
    if not worker.user.is_active:
        raise BusinessRuleError("這位維護人員的帳號已停用。")

    zipcode = zipcode_of_wish(wish.pk)
    if zipcode is not None and not WorkerArea.objects.filter(user=worker, zipcode_id=zipcode).exists():
        raise BusinessRuleError(f"許願地點（郵遞區號 {zipcode}）不在這位維護人員的服務範圍內。")

    wish.worker = worker.user
    wish.save(update_fields=["worker"])
    return wish


@transaction.atomic
def plant_wish(*, worker, wish_id, tree_id, zipcode, address=None, latitude=None, longitude=None):
    """維護人員回報完成種植：新增一棵路樹，並把許願標示為 planted。"""
    wish = get_or_404(WishRequest.objects.select_for_update(), "找不到這筆許願。", pk=wish_id)
    if wish.worker_id != worker.pk:
        raise PermissionDenied("只能回報分派給自己的種植工作。")
    if wish.status != WishRequest.Status.APPROVED:
        raise BusinessRuleError("這筆許願目前不在待種植狀態。")
    if Tree.objects.filter(pk=tree_id).exists():
        raise BusinessRuleError(f"路樹編號 {tree_id} 已存在。")
    if not Zipcode.objects.filter(pk=zipcode).exists():
        raise BusinessRuleError("請選擇有效的郵遞區號。")

    latitude = wish.lat if latitude is None else latitude
    longitude = wish.lng if longitude is None else longitude
    # 企畫書假設 A2：座標 {latitude, longitude} 為 TREES 的候選鍵
    if Tree.objects.filter(latitude=latitude, longitude=longitude).exists():
        raise BusinessRuleError("這個座標已經有一棵路樹了。")

    tree = Tree.objects.create(
        tree_id=tree_id,
        species_id=wish.wished_species_id,
        zipcode_id=zipcode,
        address=(address or "").strip() or wish.address,
        latitude=latitude,
        longitude=longitude,
        status=Tree.Status.ALIVE,
        health=Tree.Health.GOOD,
    )
    wish.new_tree = tree
    wish.status = WishRequest.Status.PLANTED
    wish.save(update_fields=["new_tree", "status"])
    return wish
