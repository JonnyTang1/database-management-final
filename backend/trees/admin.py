from django import forms
from django.contrib import admin
from django.db import transaction

from .models import SpeciesTrait, Tree, Zipcode
from .services import deactivate_trees


class TreeAdminForm(forms.ModelForm):
    class Meta:
        model = Tree
        fields = "__all__"

    def clean_latitude(self):
        value = self.cleaned_data["latitude"]
        if not -90 <= value <= 90:
            raise forms.ValidationError("緯度須介於 -90 與 90。")
        return value

    def clean_longitude(self):
        value = self.cleaned_data["longitude"]
        if not -180 <= value <= 180:
            raise forms.ValidationError("經度須介於 -180 與 180。")
        return value


@admin.register(Zipcode)
class ZipcodeAdmin(admin.ModelAdmin):
    list_display = ("zipcode", "borough")
    list_filter = ("borough",)
    search_fields = ("zipcode", "borough")


@admin.register(SpeciesTrait)
class SpeciesTraitAdmin(admin.ModelAdmin):
    list_display = ("spc_common", "mature_height", "root_aggressiveness", "near_wire_ok")
    list_filter = ("root_aggressiveness", "near_wire_ok")
    search_fields = ("spc_common",)


@admin.register(Tree)
class TreeAdmin(admin.ModelAdmin):
    form = TreeAdminForm
    list_display = ("tree_id", "species", "zipcode", "address", "status", "health", "adoption_open", "is_active")
    list_filter = ("status", "health", "adoption_open", "is_active", "zipcode__borough")
    search_fields = ("tree_id", "address", "species__spc_common")
    autocomplete_fields = ("species", "zipcode")
    readonly_fields = ("is_active", "removed_at")
    actions = ("deactivate_selected",)

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields + (("tree_id",) if obj else ())

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        with transaction.atomic():
            if change:
                current = Tree.objects.select_for_update().get(pk=obj.pk)
                obj.is_active = current.is_active
                obj.removed_at = current.removed_at
            super().save_model(request, obj, form, change)

    @admin.action(description="將所選路樹標示為停用")
    def deactivate_selected(self, request, queryset):
        count = deactivate_trees(queryset)
        self.message_user(request, f"已停用 {count} 棵路樹。")
