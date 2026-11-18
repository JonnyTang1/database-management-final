from django import forms
from django.contrib import admin
from django.contrib.auth.forms import ReadOnlyPasswordHashField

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


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    list_display = ("user_id", "name", "email", "role", "account_status", "last_login")
    list_filter = ("role", "account_status")
    search_fields = ("name", "email")
    ordering = ("user_id",)
    readonly_fields = ("last_login",)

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
    list_display = ("user", "employment_type", "area_source", "area_set_by", "area_set_at")
    list_filter = ("employment_type", "area_source")
    search_fields = ("user__name", "user__email")
    autocomplete_fields = ("user", "area_set_by")
