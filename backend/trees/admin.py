from django.contrib import admin

from .models import District, Inspection, MaintenanceTask, Road, Species, Tree


@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")


@admin.register(Road)
class RoadAdmin(admin.ModelAdmin):
    list_display = ("name", "district", "length_m")
    list_filter = ("district",)
    search_fields = ("name",)


@admin.register(Species)
class SpeciesAdmin(admin.ModelAdmin):
    list_display = ("common_name", "scientific_name", "pruning_cycle_months")
    search_fields = ("common_name", "scientific_name")


class InspectionInline(admin.TabularInline):
    model = Inspection
    extra = 0
    fields = ("inspected_on", "inspector", "health", "has_pests", "is_leaning", "has_broken_branches", "notes")


class TaskInline(admin.TabularInline):
    model = MaintenanceTask
    extra = 0
    fields = ("kind", "priority", "status", "assignee", "scheduled_on", "completed_on", "cost")


@admin.register(Tree)
class TreeAdmin(admin.ModelAdmin):
    list_display = ("code", "species", "road", "health", "status", "planted_on")
    list_filter = ("health", "status", "species", "road__district")
    search_fields = ("code", "road__name", "species__common_name")
    autocomplete_fields = ("species", "road")
    inlines = [InspectionInline, TaskInline]


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = ("tree", "inspected_on", "inspector", "health", "has_pests", "is_leaning")
    list_filter = ("health", "has_pests", "is_leaning", "inspected_on")
    search_fields = ("tree__code",)
    autocomplete_fields = ("tree",)


@admin.register(MaintenanceTask)
class MaintenanceTaskAdmin(admin.ModelAdmin):
    list_display = ("id", "tree", "kind", "priority", "status", "assignee", "scheduled_on", "completed_on")
    list_filter = ("status", "kind", "priority")
    search_fields = ("tree__code", "description")
    autocomplete_fields = ("tree",)
