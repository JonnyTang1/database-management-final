"""使用者帳號的寫入操作：註冊、個人資料、密碼與管理員的使用者管理。"""

from django.db import transaction
from rest_framework.exceptions import ValidationError

from core.api import BusinessRuleError, get_or_404

from .models import User, Worker


@transaction.atomic
def register_user(*, name, email, password):
    return User.objects.create_user(email=email, password=password, name=name, role=User.Role.GENERAL)


@transaction.atomic
def create_user(*, name, email, password, role, account_status, employment_type=None):
    user = User.objects.create_user(
        email=email, password=password, name=name, role=role, account_status=account_status
    )
    if role == User.Role.WORKER:
        Worker.objects.create(user=user, employment_type=employment_type)
    return user


@transaction.atomic
def update_user(*, actor, user_id, data):
    """管理員編輯使用者。

    - 不能把自己降級或停用，避免系統失去最後一位可操作的管理員
    - 已有維護人員資料（WORKER）的帳號不能改成其他角色：分派紀錄與服務範圍都依附在上面
    - 改成維護人員時建立 WORKER，聘用類型可隨時修改
    """
    user = get_or_404(User.objects.select_for_update(), "找不到這位使用者。", pk=user_id)
    role = data.get("role", user.role)
    status = data.get("account_status", user.account_status)

    if user.pk == actor.pk and (role != User.Role.ADMIN or status != User.AccountStatus.ACTIVE):
        raise BusinessRuleError("不能變更自己的角色或停用自己的帳號。")

    worker = Worker.objects.select_for_update().filter(pk=user.pk).first()
    if worker and role != User.Role.WORKER:
        raise BusinessRuleError("此使用者已有維護人員資料（服務範圍、分派紀錄），無法改為其他角色。")

    for field in ("name", "email", "role", "account_status"):
        if field in data:
            setattr(user, field, data[field])
    user.save()

    if role == User.Role.WORKER:
        employment_type = data.get("employment_type")
        if worker is None:
            Worker.objects.create(user=user, employment_type=employment_type)
        elif employment_type and employment_type != worker.employment_type:
            worker.employment_type = employment_type
            worker.save(update_fields=["employment_type"])
    return user


def set_password(*, user, password):
    if not password:
        raise ValidationError({"new_password": ["請輸入新密碼。"]})
    user.set_password(password)
    user.save(update_fields=["password"])
    return user
