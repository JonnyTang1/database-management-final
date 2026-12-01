"""USERS / WORKER / WORKER_AREA 的輸入驗證與輸出格式（對應前端 types.ts 的 UserBrief、Worker）。"""

from collections.abc import Mapping

from rest_framework import serializers

from trees.models import Zipcode



def user_brief(user):
    return {"user_id": user.user_id, "name": user.name, "email": user.email, "role": user.role}


def worker_data(worker, open_assignments=0):
    user = worker.user
    return {
        "user_id": worker.user_id,
        "name": user.name,
        "email": user.email,
        "employment_type": worker.employment_type,
        "area_source": worker.area_source,
        "area_set_by": worker.area_set_by_id,
        "area_set_by_name": worker.area_set_by.name if worker.area_set_by_id else None,
        "area_set_at": worker.area_set_at,
        # WORKER_AREA 展開後的郵遞區號清單
        "zipcodes": sorted(a.zipcode_id for a in worker.areas.all()),
        # 目前手上待處理的分派數，供管理員分派時參考負載
        "open_assignments": open_assignments,
    }


def worker_list_data(queryset):
    from tickets.selectors import open_assignment_counts

    workers = list(queryset.select_related("user", "area_set_by").prefetch_related("areas"))
    counts = open_assignment_counts([w.user_id for w in workers])
    return [worker_data(w, counts.get(w.user_id, 0)) for w in workers]


class ZipcodeStringField(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class WorkerAreaUpdateSerializer(serializers.Serializer):
    zipcodes = serializers.ListField(
        child=ZipcodeStringField(max_length=5, trim_whitespace=False),
        allow_empty=False,
        error_messages={"empty": "請至少選擇一個郵遞區號。"},
    )

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            extra = set(data) - {"zipcodes"}
            if extra:
                raise serializers.ValidationError({key: ["不允許修改此欄位。"] for key in sorted(extra)})
        return super().to_internal_value(data)

    def validate_zipcodes(self, values):
        if len(values) != len(set(values)):
            raise serializers.ValidationError("郵遞區號不可重複。")
        found = set(Zipcode.objects.filter(pk__in=values).values_list("pk", flat=True))
        missing = sorted(set(values) - found)
        if missing:
            raise serializers.ValidationError("找不到郵遞區號：" + ", ".join(missing))
        return values


