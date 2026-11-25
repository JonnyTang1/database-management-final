from rest_framework.permissions import BasePermission


def is_admin(user):
    return bool(user and user.is_authenticated and user.is_active and user.role == "admin")


class IsAdminRole(BasePermission):
    """僅限 role = admin 的使用者。"""

    message = "僅限管理員操作"

    def has_permission(self, request, view):
        return is_admin(request.user)
