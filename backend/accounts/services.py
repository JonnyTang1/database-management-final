"""維護人員服務範圍的寫入操作（企畫書功能 1.1.3-1、1.1.4-6）。"""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from core.api import get_or_404

from .models import User, Worker, WorkerArea
from .serializers import WorkerAreaUpdateSerializer


@transaction.atomic
def replace_worker_areas(*, actor, worker_id, data, by_admin):
    """整批覆寫 WORKER_AREA。

    維護人員自行設定時 area_source = self；管理員指定時 area_source = admin，並鎖定自行修改的權限。
    """
    if not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied()
    if by_admin:
        if actor.role != User.Role.ADMIN:
            raise PermissionDenied()
    elif actor.role != User.Role.WORKER or actor.pk != worker_id:
        raise PermissionDenied()

    # 先鎖住該維護人員，再檢查是否已被管理員鎖定
    worker = get_or_404(Worker.objects.select_for_update(), "找不到維護人員資料。", pk=worker_id)
    if not by_admin and worker.area_source == Worker.AreaSource.ADMIN:
        raise PermissionDenied("服務範圍已由管理員指定，無法自行修改。")

    serializer = WorkerAreaUpdateSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    zipcodes = serializer.validated_data["zipcodes"]

    WorkerArea.objects.filter(user=worker).delete()
    WorkerArea.objects.bulk_create([WorkerArea(user=worker, zipcode_id=zipcode) for zipcode in zipcodes])
    worker.area_source = Worker.AreaSource.ADMIN if by_admin else Worker.AreaSource.SELF
    worker.area_set_by = actor if by_admin else None
    worker.area_set_at = timezone.now()
    worker.save(update_fields=["area_source", "area_set_by", "area_set_at"])
    return worker


@transaction.atomic
def unlock_worker_area(*, worker_id):
    """管理員解除鎖定：改回由維護人員自行設定，保留目前的範圍。"""
    worker = get_or_404(Worker.objects.select_for_update(), "找不到維護人員資料。", pk=worker_id)
    worker.area_source = Worker.AreaSource.SELF
    worker.area_set_by = None
    worker.area_set_at = timezone.now()
    worker.save(update_fields=["area_source", "area_set_by", "area_set_at"])
    return worker
