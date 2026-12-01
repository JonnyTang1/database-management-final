from django.contrib import admin

from .models import Adoption, AdoptionApplication, CareLog, Suspension, Violation


@admin.register(AdoptionApplication)
class AdoptionApplicationAdmin(admin.ModelAdmin):
    list_display = ("application_id", "user", "tree", "status", "applied_at", "reviewed_by")
    list_filter = ("status",)
    search_fields = ("user__name", "user__email", "tree__tree_id")
    raw_id_fields = ("tree",)
    autocomplete_fields = ("user", "reviewed_by")


@admin.register(Adoption)
class AdoptionAdmin(admin.ModelAdmin):
    list_display = ("application", "adopted_at", "released_at", "end_reason", "suspension")
    list_filter = ("end_reason",)
    raw_id_fields = ("application", "suspension")


@admin.register(Suspension)
class SuspensionAdmin(admin.ModelAdmin):
    list_display = ("suspension_id", "user", "suspended_by", "suspended_at", "lifted_by", "lifted_at")
    list_filter = (("lifted_at", admin.EmptyFieldListFilter),)
    autocomplete_fields = ("user", "suspended_by", "lifted_by")


@admin.register(CareLog)
class CareLogAdmin(admin.ModelAdmin):
    list_display = ("log_id", "adoption", "work_date", "status", "points_earned", "submitted_at")
    list_filter = ("status",)
    raw_id_fields = ("adoption",)
    autocomplete_fields = ("reviewed_by",)


@admin.register(Violation)
class ViolationAdmin(admin.ModelAdmin):
    list_display = ("violation_id", "adoption", "ticket", "points_deducted", "recorded_by", "recorded_at")
    raw_id_fields = ("adoption", "ticket")
    autocomplete_fields = ("recorded_by",)
