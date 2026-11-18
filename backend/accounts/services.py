from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from .models import User, Worker, WorkerArea
from .serializers import WorkerAreaUpdateSerializer, WorkerSerializer


@transaction.atomic
def replace_worker_areas(*, actor, worker_id, data, by_admin):
    if not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied()
    if by_admin:
        if actor.role != User.Role.ADMIN:
            raise PermissionDenied()
    elif actor.role != User.Role.WORKER or actor.pk != worker_id:
        raise PermissionDenied()

    # Serialize changes to the same worker before checking the admin lock.
    worker = get_object_or_404(Worker.objects.select_for_update(), pk=worker_id)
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
    return WorkerSerializer(worker).data
