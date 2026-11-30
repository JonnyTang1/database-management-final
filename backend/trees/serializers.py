"""ZIPCODE / SPECIES_TRAIT / TREES 的輸入驗證與輸出格式（對應前端 types.ts 的 Zipcode、SpeciesTrait、Tree）。"""

from collections.abc import Mapping

from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import SpeciesTrait, Tree, Zipcode


class ZipcodeSerializer(serializers.ModelSerializer):
    # 該區使用中的路樹數（selectors.zipcodes_with_count 的 annotate）
    tree_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Zipcode
        fields = ("zipcode", "borough", "tree_count")
        read_only_fields = fields


class ZipcodeGeoSerializer(ZipcodeSerializer):
    """附上由路樹座標推估的中心（selectors.zipcodes_with_count(geo=True)）。"""

    center_lat = serializers.FloatField(read_only=True, allow_null=True)
    center_lng = serializers.FloatField(read_only=True, allow_null=True)

    class Meta(ZipcodeSerializer.Meta):
        fields = ZipcodeSerializer.Meta.fields + ("center_lat", "center_lng")
        read_only_fields = fields


class SpeciesTraitSerializer(serializers.ModelSerializer):
    class Meta:
        model = SpeciesTrait
        fields = ("spc_common", "mature_height", "root_aggressiveness", "near_wire_ok")
        read_only_fields = fields


class TreeSerializer(serializers.ModelSerializer):
    """路樹的讀寫；tree_id 沿用原始資料集編號，新增時由使用者輸入，建立後不可修改。"""

    tree_id = serializers.IntegerField(
        min_value=-2147483648,
        max_value=2147483647,
        validators=[UniqueValidator(queryset=Tree.objects.all(), message="路樹編號已存在。")],
    )
    spc_common = serializers.PrimaryKeyRelatedField(
        source="species", queryset=SpeciesTrait.objects.all(), allow_null=True, required=False
    )
    zipcode = serializers.PrimaryKeyRelatedField(queryset=Zipcode.objects.all())
    borough = serializers.CharField(source="zipcode.borough", read_only=True)
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    health = serializers.ChoiceField(choices=Tree.Health.choices, allow_null=True, required=False)
    # 衍生欄位（selectors.trees_with_stats 的 annotate）
    is_adopted = serializers.BooleanField(read_only=True, default=False)
    adopter_name = serializers.CharField(read_only=True, default=None)
    open_ticket_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Tree
        fields = (
            "tree_id", "spc_common", "zipcode", "borough", "address", "latitude", "longitude", "status", "health",
            "root_stone", "trunk_wire", "brch_light", "brch_shoe", "adoption_open", "is_active", "removed_at",
            "is_adopted", "adopter_name", "open_ticket_count",
        )
        read_only_fields = ("borough", "is_active", "removed_at", "is_adopted", "adopter_name", "open_ticket_count")

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            # 前端編輯時會把整筆資料送回來，唯讀欄位直接忽略；其餘未定義的欄位視為錯誤
            data = {k: v for k, v in data.items() if k not in self.Meta.read_only_fields}
            forbidden = set(data) - set(self.fields)
            if self.instance is not None and "tree_id" in data and data["tree_id"] != self.instance.tree_id:
                forbidden.add("tree_id")
            if forbidden:
                raise serializers.ValidationError({name: ["不允許修改此欄位。"] for name in sorted(forbidden)})
            if self.instance is not None:
                data.pop("tree_id", None)
        return super().to_internal_value(data)


class TreeMapSerializer(serializers.ModelSerializer):
    """地圖標記用的精簡欄位（對應前端 types.ts 的 MapTree）；座標輸出為數字。"""

    latitude = serializers.FloatField(read_only=True)
    longitude = serializers.FloatField(read_only=True)
    spc_common = serializers.CharField(source="species_id", read_only=True, allow_null=True)
    is_adopted = serializers.BooleanField(read_only=True, default=False)
    open_ticket_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Tree
        fields = (
            "tree_id", "latitude", "longitude", "spc_common", "address", "zipcode", "status", "health",
            "adoption_open", "is_active", "is_adopted", "open_ticket_count",
        )
        read_only_fields = fields
