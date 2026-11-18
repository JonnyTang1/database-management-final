from django.contrib import admin

from .models import WishRequest


@admin.register(WishRequest)
class WishRequestAdmin(admin.ModelAdmin):
    list_display = ("wish_id", "requester", "wished_species", "address", "status", "worker", "created_at")
    list_filter = ("status",)
    search_fields = ("address", "requester__name")
    raw_id_fields = ("new_tree",)
    autocomplete_fields = ("requester", "wished_species", "worker", "reviewed_by")
