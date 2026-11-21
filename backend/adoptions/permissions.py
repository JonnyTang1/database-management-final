"""認養與種樹許願共用的權限與錯誤型別。

角色判斷一律依 USERS.role（見 accounts/models.py），與 accounts / trees 的寫法一致。
"""

from rest_framework import status
from rest_framework.exceptions import APIException, NotFound
from rest_framework.permissions import BasePermission

from accounts.models import User


class BusinessRuleError(APIException):
    """違反業務規則（例如重複申請、已審核過）；回傳 400 與 {"detail": "..."}。"""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "操作不符合業務規則。"
    default_code = "business_rule"


def is_admin(user):
    return user.is_authenticated and user.is_active and user.role == User.Role.ADMIN


def is_worker(user):
    return user.is_authenticated and user.is_active and user.role == User.Role.WORKER


class IsBusinessAdmin(BasePermission):
    message = "此功能僅限管理員使用。"

    def has_permission(self, request, view):
        return is_admin(request.user)


class IsWorker(BasePermission):
    message = "此功能僅限維護人員使用。"

    def has_permission(self, request, view):
        return is_worker(request.user)


def get_or_404(queryset, message, **lookup):
    """與 get_object_or_404 相同，但可自訂中文錯誤訊息；queryset 可為 Manager 或 QuerySet。"""
    obj = queryset.filter(**lookup).first()
    if obj is None:
        raise NotFound(message)
    return obj


def flag(request, name):
    """查詢參數 ?name=true；其他值一律視為 False。"""
    return request.query_params.get(name, "").lower() == "true"
