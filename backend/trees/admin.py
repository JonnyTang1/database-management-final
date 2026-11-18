from django.contrib import admin

from .models import SpeciesTrait, Tree, Zipcode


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
    list_display = ("tree_id", "species", "zipcode", "address", "status", "health", "adoption_open", "is_active")
    list_filter = ("status", "health", "adoption_open", "is_active", "zipcode__borough")
    search_fields = ("tree_id", "address", "species__spc_common")
    autocomplete_fields = ("species", "zipcode")
