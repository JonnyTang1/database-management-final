"""使用者帳號（註冊、個人資料、密碼、管理員的使用者管理）的輸入驗證與輸出格式。

對應前端 types.ts 的 User、ManagedUser。
"""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from core.api import StrictInputSerializer

from .models import User, Worker


def managed_user_data(user):
    """管理員檢視的使用者資料；維護人員另附聘用類型。"""
    worker = getattr(user, "worker_profile", None) if user.role == User.Role.WORKER else None
    return {
        "user_id": user.user_id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "account_status": user.account_status,
        "last_login": user.last_login,
        "employment_type": worker.employment_type if worker else None,
    }


def _check_password(password, user=None):
    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages)) from None
    return password


class EmailField(serializers.EmailField):
    """email 一律轉小寫比對，避免大小寫不同而重複註冊。"""

    def to_internal_value(self, data):
        return super().to_internal_value(data).strip().lower()


def _unique_email(email, exclude_pk=None):
    queryset = User.objects.filter(email__iexact=email)
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    if queryset.exists():
        raise serializers.ValidationError("這個電子郵件已經註冊過。")
    return email


class RegisterSerializer(StrictInputSerializer):
    """公開註冊：只能建立一般使用者。"""

    name = serializers.CharField(max_length=50, trim_whitespace=True)
    email = EmailField(max_length=100)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        return _unique_email(value)

    def validate(self, attrs):
        # 密碼不可與姓名、email 太相似，需要先組出暫時的使用者給驗證器比對
        try:
            validate_password(attrs["password"], User(name=attrs["name"], email=attrs["email"]))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from None
        return attrs


class ProfileUpdateSerializer(StrictInputSerializer):
    name = serializers.CharField(max_length=50, trim_whitespace=True, required=False)
    email = EmailField(max_length=100, required=False)

    def validate_email(self, value):
        return _unique_email(value, exclude_pk=self.context["user"].pk)


class PasswordChangeSerializer(StrictInputSerializer):
    current_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)

    def validate_current_password(self, value):
        if not self.context["user"].check_password(value):
            raise serializers.ValidationError("目前的密碼不正確。")
        return value

    def validate(self, attrs):
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError({"new_password": ["新密碼不可與目前的密碼相同。"]})
        try:
            validate_password(attrs["new_password"], self.context["user"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)}) from None
        return attrs


class PasswordResetSerializer(StrictInputSerializer):
    """管理員重設他人密碼（不需要舊密碼）。"""

    new_password = serializers.CharField(trim_whitespace=False)

    def validate_new_password(self, value):
        return _check_password(value, self.context["user"])


class ManagedUserSerializer(StrictInputSerializer):
    """管理員建立 / 編輯使用者。建立時 password 必填；role = worker 時 employment_type 必填。"""

    name = serializers.CharField(max_length=50, trim_whitespace=True)
    email = EmailField(max_length=100)
    role = serializers.ChoiceField(choices=User.Role.choices)
    account_status = serializers.ChoiceField(choices=User.AccountStatus.choices, default=User.AccountStatus.ACTIVE)
    employment_type = serializers.ChoiceField(
        choices=Worker.EmploymentType.choices, required=False, allow_null=True
    )
    password = serializers.CharField(write_only=True, trim_whitespace=False, required=False)

    def validate_email(self, value):
        instance = self.context.get("instance")
        return _unique_email(value, exclude_pk=instance.pk if instance else None)

    def validate(self, attrs):
        instance = self.context.get("instance")
        if instance is None:
            if not attrs.get("password"):
                raise serializers.ValidationError({"password": ["請設定初始密碼。"]})
            probe = User(name=attrs.get("name", ""), email=attrs.get("email", ""))
            try:
                validate_password(attrs["password"], probe)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"password": list(exc.messages)}) from None
        elif "password" in attrs:
            raise serializers.ValidationError({"password": ["請使用重設密碼功能。"]})

        role = attrs.get("role", instance.role if instance else None)
        if role == User.Role.WORKER:
            has_profile = instance is not None and Worker.objects.filter(pk=instance.pk).exists()
            if not attrs.get("employment_type") and not has_profile:
                raise serializers.ValidationError({"employment_type": ["維護人員須選擇聘用類型。"]})
        elif attrs.get("employment_type"):
            raise serializers.ValidationError({"employment_type": ["只有維護人員需要聘用類型。"]})
        return attrs
