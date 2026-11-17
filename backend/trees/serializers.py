from django.utils import timezone
from rest_framework import serializers

from .models import District, Inspection, MaintenanceTask, Road, Species, Tree


class DistrictSerializer(serializers.ModelSerializer):
    road_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = District
        fields = ["id", "name", "code", "road_count"]


class RoadSerializer(serializers.ModelSerializer):
    district_name = serializers.CharField(source="district.name", read_only=True)
    tree_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Road
        fields = ["id", "district", "district_name", "name", "length_m", "tree_count"]


class SpeciesSerializer(serializers.ModelSerializer):
    tree_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Species
        fields = ["id", "common_name", "scientific_name", "pruning_cycle_months", "notes", "tree_count"]


class TreeSerializer(serializers.ModelSerializer):
    species_name = serializers.CharField(source="species.common_name", read_only=True)
    road_name = serializers.CharField(source="road.name", read_only=True)
    district_name = serializers.CharField(source="road.district.name", read_only=True)
    health_display = serializers.CharField(source="get_health_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    last_inspected_on = serializers.DateField(read_only=True)
    open_task_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Tree
        fields = [
            "id", "code", "species", "species_name", "road", "road_name", "district_name",
            "latitude", "longitude", "height_m", "dbh_cm", "planted_on",
            "health", "health_display", "status", "status_display", "notes",
            "last_inspected_on", "open_task_count", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class InspectionSerializer(serializers.ModelSerializer):
    tree_code = serializers.CharField(source="tree.code", read_only=True)
    inspector_name = serializers.CharField(source="inspector.username", read_only=True, default=None)
    health_display = serializers.CharField(source="get_health_display", read_only=True)

    class Meta:
        model = Inspection
        fields = [
            "id", "tree", "tree_code", "inspector", "inspector_name", "inspected_on",
            "health", "health_display", "has_pests", "is_leaning", "has_broken_branches", "notes",
            "created_at",
        ]
        # 巡查人員一律為目前登入者
        read_only_fields = ["inspector", "created_at"]

    def validate_inspected_on(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("巡查日期不可晚於今天")
        return value


class MaintenanceTaskSerializer(serializers.ModelSerializer):
    tree_code = serializers.CharField(source="tree.code", read_only=True)
    road_name = serializers.CharField(source="tree.road.name", read_only=True)
    assignee_name = serializers.CharField(source="assignee.username", read_only=True, default=None)
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    priority_display = serializers.CharField(source="get_priority_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = MaintenanceTask
        fields = [
            "id", "tree", "tree_code", "road_name", "inspection",
            "kind", "kind_display", "priority", "priority_display", "status", "status_display",
            "assignee", "assignee_name", "scheduled_on", "completed_on", "cost", "description",
            "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, attrs):
        status = attrs.get("status", getattr(self.instance, "status", None))
        # 標記完成但沒填完成日期時，預設為今天
        if status == MaintenanceTask.Status.DONE and not attrs.get(
            "completed_on", getattr(self.instance, "completed_on", None)
        ):
            attrs["completed_on"] = timezone.localdate()
        inspection = attrs.get("inspection")
        tree = attrs.get("tree", getattr(self.instance, "tree", None))
        if inspection and tree and inspection.tree_id != tree.id:
            raise serializers.ValidationError({"inspection": "來源巡查必須是同一株路樹"})
        return attrs
