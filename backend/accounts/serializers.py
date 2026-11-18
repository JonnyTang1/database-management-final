from collections.abc import Mapping

from rest_framework import serializers

from trees.models import Zipcode

from .models import Worker


class WorkerSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(source="user.name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    zipcodes = serializers.SerializerMethodField()

    class Meta:
        model = Worker
        fields = ("user_id", "name", "email", "employment_type", "area_source", "area_set_by", "area_set_at", "zipcodes")
        read_only_fields = fields

    def get_zipcodes(self, worker):
        return list(worker.areas.order_by("zipcode_id").values_list("zipcode_id", flat=True))


class ZipcodeStringField(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class WorkerAreaUpdateSerializer(serializers.Serializer):
    zipcodes = serializers.ListField(child=ZipcodeStringField(max_length=5, trim_whitespace=False), allow_empty=False)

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
