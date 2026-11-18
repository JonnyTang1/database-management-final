from rest_framework import serializers

from .models import SpeciesTrait, Zipcode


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
