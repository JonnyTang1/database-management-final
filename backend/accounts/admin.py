from django import forms
from django.contrib import admin
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.core.exceptions import PermissionDenied
from django.db import transaction

from .models import User, Worker


class UserCreationForm(forms.ModelForm):
    password1 = forms.CharField(label="密碼", widget=forms.PasswordInput)
    password2 = forms.CharField(label="確認密碼", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ("email", "name", "role", "account_status")

    def clean_password2(self):
        p1, p2 = self.cleaned_data.get("password1"), self.cleaned_data.get("password2")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("兩次輸入的密碼不一致")
        return p2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class UserChangeForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField(label="密碼", help_text="密碼以雜湊儲存，無法直接查看。")

    class Meta:
        model = User
        fields = ("email", "name", "role", "account_status", "password")

    def clean_role(self):
        role = self.cleaned_data["role"]
        if self.instance.pk and role != User.Role.WORKER and Worker.objects.filter(pk=self.instance.pk).exists():
            raise forms.ValidationError("此使用者仍有維護人員資料，無法變更為其他角色。")
        return role


class WorkerAdminForm(forms.ModelForm):
    class Meta:
        model = Worker
        fields = "__all__"

    def clean_user(self):
        user = self.cleaned_data["user"]
        if user.role != User.Role.WORKER:
            raise forms.ValidationError("只能為維護人員角色建立資料。")
        return user


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    list_display = ("user_id", "name", "email", "role", "account_status", "last_login")
    list_filter = ("role", "account_status")
    search_fields = ("name", "email")
    ordering = ("user_id",)
    readonly_fields = ("last_login",)

    def has_delete_permission(self, request, obj=None):
        allowed = super().has_delete_permission(request, obj)
        return allowed and (obj is None or not Worker.objects.filter(user_id=obj.pk).exists())

    def delete_model(self, request, obj):
        with transaction.atomic():
            User.objects.select_for_update().get(pk=obj.pk)
            if Worker.objects.filter(user_id=obj.pk).exists():
                raise PermissionDenied
            super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        with transaction.atomic():
            user_ids = list(queryset.order_by("pk").values_list("pk", flat=True))
            list(User.objects.select_for_update().filter(pk__in=user_ids).order_by("pk"))
            if Worker.objects.filter(user_id__in=user_ids).exists():
                raise PermissionDenied
            super().delete_queryset(request, User.objects.filter(pk__in=user_ids))

    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs["form"] = self.add_form
        return super().get_form(request, obj, **kwargs)

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("email", "name", "role", "account_status", "password1", "password2")
        return ("email", "name", "role", "account_status", "password", "last_login")


@admin.register(Worker)
class WorkerAdmin(admin.ModelAdmin):
    form = WorkerAdminForm
    list_display = ("user", "employment_type", "area_source", "area_set_by", "area_set_at")
    list_filter = ("employment_type", "area_source")
    search_fields = ("user__name", "user__email")
    autocomplete_fields = ("user", "area_set_by")
    readonly_fields = ("area_source", "area_set_by", "area_set_at")

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields + (("user",) if obj else ())
