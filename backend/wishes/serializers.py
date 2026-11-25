"""種樹許願的輸入驗證與輸出格式（對應前端 types.ts 的 Wish、WishInput、PlantInput）。"""

from decimal import ROUND_HALF_UP, Decimal

from rest_framework import serializers

from adoptions.serializers import StrictInputSerializer


class CoordinateField(serializers.FloatField):
    """接受數字座標並四捨五入到 6 位小數（對應 DECIMAL(9,6)），地圖點選的座標常超過 6 位。"""

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        return Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


class WishCreateSerializer(StrictInputSerializer):
    wished_species = serializers.CharField(max_length=60)
    address = serializers.CharField(max_length=150, trim_whitespace=True)
    lat = CoordinateField(min_value=-90, max_value=90)
    lng = CoordinateField(min_value=-180, max_value=180)


class WishReviewSerializer(StrictInputSerializer):
    status = serializers.ChoiceField(choices=["approved", "rejected"], error_messages={
        "invalid_choice": "審核結果只能是 approved 或 rejected。",
    })


class WishAssignSerializer(StrictInputSerializer):
    worker_id = serializers.IntegerField()


class PlantSerializer(StrictInputSerializer):
    tree_id = serializers.IntegerField(min_value=1, max_value=2147483647)
    zipcode = serializers.CharField(max_length=5)
    address = serializers.CharField(max_length=150, required=False, allow_blank=True)
    latitude = CoordinateField(min_value=-90, max_value=90, required=False, allow_null=True)
    longitude = CoordinateField(min_value=-180, max_value=180, required=False, allow_null=True)


def wish_data(wish):
    return {
        "wish_id": wish.wish_id,
        "requester_id": wish.requester_id,
        "requester_name": wish.requester.name,
        "wished_species": wish.wished_species_id,
        "worker_id": wish.worker_id,
        "worker_name": wish.worker.name if wish.worker_id else None,
        "new_tree_id": wish.new_tree_id,
        "address": wish.address,
        "lat": float(wish.lat),
        "lng": float(wish.lng),
        "reviewed_by": wish.reviewed_by_id,
        "reviewed_by_name": wish.reviewed_by.name if wish.reviewed_by_id else None,
        "reviewed_at": wish.reviewed_at,
        "status": wish.status,
        "created_at": wish.created_at,
        # 由 lat/lng 推定（最近的使用中路樹），見 services.nearest_zipcode_subquery
        "zipcode": getattr(wish, "derived_zipcode", None),
    }
