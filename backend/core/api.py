"""各 app 共用的 API 工具：權限、錯誤型別、分頁、查詢參數與輸入驗證。

所有業務 API 都遵循 docs/frontend-api.md 的全域約定：
- 錯誤回 {"detail": "中文訊息"}（400 業務規則、401 未登入、403 角色不符、404 找不到）
- 列表分頁為 DRF PageNumberPagination：{count, next, previous, results}
- 角色一律依 USERS.role 判斷（見 accounts/models.py）
"""

from collections.abc import Mapping

from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import BasePermission

from accounts.models import User


class BusinessRuleError(APIException):
    """違反業務規則（例如重複申請、已審核過）；回傳 400 與 {"detail": "..."}。"""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "操作不符合業務規則。"
    default_code = "business_rule"


# ---------------------------------------------------------------- 角色

def is_admin(user):
    return bool(user and user.is_authenticated and user.is_active and user.role == User.Role.ADMIN)


def is_worker(user):
    return bool(user and user.is_authenticated and user.is_active and user.role == User.Role.WORKER)


class IsBusinessAdmin(BasePermission):
    message = "此功能僅限管理員使用。"

    def has_permission(self, request, view):
        return is_admin(request.user)


class IsWorker(BasePermission):
    message = "此功能僅限維護人員使用。"

    def has_permission(self, request, view):
        return is_worker(request.user)


class IsAdminForWrites(BasePermission):
    """讀取公開（含未登入），寫入僅限管理員。"""

    message = "此功能僅限管理員使用。"

    def has_permission(self, request, view):
        return request.method in ("GET", "HEAD", "OPTIONS") or is_admin(request.user)


# ---------------------------------------------------------------- 查詢

def get_or_404(queryset, message, **lookup):
    """與 get_object_or_404 相同，但可自訂中文錯誤訊息；queryset 可為 Manager 或 QuerySet。"""
    obj = queryset.filter(**lookup).first()
    if obj is None:
        raise NotFound(message)
    return obj


def flag(request, name):
    """查詢參數 ?name=true；其他值一律視為 False。"""
    return request.query_params.get(name, "").lower() == "true"


def int_param(request, name):
    value = request.query_params.get(name)
    if value in (None, ""):
        return None
    try:
        return int(value)
    except ValueError:
        raise ValidationError({name: ["請輸入整數。"]}) from None


def status_filter(request, queryset, choices, param="status", field="status"):
    value = request.query_params.get(param, "")
    if value:
        if value not in choices:
            raise ValidationError({param: [f"不支援的狀態：{value}"]})
        queryset = queryset.filter(**{field: value})
    return queryset


# ---------------------------------------------------------------- 分頁

class StandardPagination(PageNumberPagination):
    """{count, next, previous, results}，預設每頁 20 筆。"""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


def paginated(request, view, queryset, to_data):
    paginator = StandardPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(to_data(page))


# ---------------------------------------------------------------- 輸入

def validated(serializer_class, request, **kwargs):
    serializer = serializer_class(data=request.data, **kwargs)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class StrictInputSerializer(serializers.Serializer):
    """拒絕未定義的欄位，避免前端誤送的欄位被默默忽略。"""

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            extra = set(data) - set(self.fields)
            if extra:
                raise serializers.ValidationError({key: ["不允許的欄位。"] for key in sorted(extra)})
        return super().to_internal_value(data)


class PhotoUrlsField(serializers.ListField):
    """照片路徑陣列（對應 *_PHOTO.photo_url VARCHAR(255)）；自動去除空白與重複。"""

    def __init__(self, **kwargs):
        kwargs.setdefault("child", serializers.CharField(max_length=255, allow_blank=True))
        kwargs.setdefault("required", False)
        kwargs.setdefault("default", list)
        kwargs.setdefault("max_length", 10)
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        values = super().to_internal_value(data)
        return list(dict.fromkeys(v.strip() for v in values if v and v.strip()))
