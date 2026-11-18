from collections.abc import Mapping

from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import SpeciesTrait, Tree, Zipcode


class ZipcodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Zipcode
        fields = ("zipcode", "borough")
        read_only_fields = fields


class SpeciesTraitSerializer(serializers.ModelSerializer):
    class Meta:
        model = SpeciesTrait
        fields = ("spc_common", "mature_height", "root_aggressiveness", "near_wire_ok")
        read_only_fields = fields


class TreeSerializer(serializers.ModelSerializer):
    tree_id = serializers.IntegerField(
        min_value=-2147483648, max_value=2147483647, validators=[UniqueValidator(queryset=Tree.objects.all())]
    )
    spc_common = serializers.PrimaryKeyRelatedField(
        source="species", queryset=SpeciesTrait.objects.all(), allow_null=True, required=False
    )
    zipcode = serializers.PrimaryKeyRelatedField(queryset=Zipcode.objects.all())
    borough = serializers.CharField(source="zipcode.borough", read_only=True)
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    health = serializers.ChoiceField(choices=Tree.Health.choices, allow_null=True, required=False)

    class Meta:
        model = Tree
        fields = (
            "tree_id", "spc_common", "zipcode", "borough", "address", "latitude", "longitude", "status", "health",
            "root_stone", "trunk_wire", "brch_light", "brch_shoe", "adoption_open", "is_active", "removed_at",
        )
        read_only_fields = ("borough", "is_active", "removed_at")

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            forbidden = set(data) - (set(self.fields) - set(self.Meta.read_only_fields))
            if self.instance is not None and "tree_id" in data:
                forbidden.add("tree_id")
            if forbidden:
                raise serializers.ValidationError({name: ["不允許修改此欄位。"] for name in sorted(forbidden)})
        return super().to_internal_value(data)
