"""使用者帳號 API。

- /api/auth/register/                    公開註冊（一般使用者），成功後直接登入
- /api/accounts/me/                      個人資料（GET / PATCH {name, email}）
- /api/accounts/me/password/             變更密碼 {current_password, new_password}
- /api/accounts/users/                   管理員：使用者列表（分頁）/ 建立使用者
- /api/accounts/users/<id>/              管理員：查詢 / 編輯（不可刪除，改用停用）
- /api/accounts/users/<id>/password/     管理員：重設密碼 {new_password}
"""

from django.contrib.auth import login, update_session_auth_hash
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from core.api import IsBusinessAdmin, get_or_404, paginated, validated
from core.views import user_payload

from . import user_services
from .models import User
from .user_serializers import (
    ManagedUserSerializer,
    PasswordChangeSerializer,
    PasswordResetSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    managed_user_data,
)


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    """POST {name, email, password}：建立一般使用者並登入。已登入時不可再註冊。"""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        if request.user.is_authenticated:
            return Response({"detail": "您已經登入，請先登出再註冊新帳號。"}, status=status.HTTP_400_BAD_REQUEST)
        data = validated(RegisterSerializer, request)
        user = user_services.register_user(**data)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return Response({"user": user_payload(user)}, status=status.HTTP_201_CREATED)


class MyProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"user": user_payload(request.user)})

    def patch(self, request):
        data = validated(ProfileUpdateSerializer, request, context={"user": request.user})
        user = request.user
        for field, value in data.items():
            setattr(user, field, value)
        user.save(update_fields=list(data) or None)
        return Response({"user": user_payload(user)})


class MyPasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = validated(PasswordChangeSerializer, request, context={"user": request.user})
        user_services.set_password(user=request.user, password=data["new_password"])
        # 變更密碼會使其他裝置的 session 失效，但保留目前這個
        update_session_auth_hash(request, request.user)
        return Response({"detail": "密碼已更新。"})


class UserListCreateView(APIView):
    """GET ?search=&role=&account_status=&page=&page_size=；POST 建立使用者。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request):
        params = request.query_params
        queryset = User.objects.select_related("worker_profile").order_by("user_id")
        search = params.get("search", "").strip()
        if search:
            cond = Q(name__icontains=search) | Q(email__icontains=search)
            if search.isdigit():
                cond |= Q(user_id=int(search))
            queryset = queryset.filter(cond)
        for param, choices in (("role", User.Role.values), ("account_status", User.AccountStatus.values)):
            value = params.get(param, "")
            if value:
                if value not in choices:
                    return Response({param: [f"不支援的值：{value}"]}, status=status.HTTP_400_BAD_REQUEST)
                queryset = queryset.filter(**{param: value})
        return paginated(request, self, queryset, lambda page: [managed_user_data(u) for u in page])

    def post(self, request):
        data = validated(ManagedUserSerializer, request, context={"instance": None})
        user = user_services.create_user(**data)
        return Response(managed_user_data(user), status=status.HTTP_201_CREATED)


def _managed(user_id):
    return managed_user_data(User.objects.select_related("worker_profile").get(pk=user_id))


class UserDetailView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request, user_id):
        get_or_404(User.objects, "找不到這位使用者。", pk=user_id)
        return Response(_managed(user_id))

    def patch(self, request, user_id):
        instance = get_or_404(User.objects, "找不到這位使用者。", pk=user_id)
        serializer = ManagedUserSerializer(data=request.data, partial=True, context={"instance": instance})
        serializer.is_valid(raise_exception=True)
        user_services.update_user(actor=request.user, user_id=user_id, data=serializer.validated_data)
        return Response(_managed(user_id))


class UserPasswordResetView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, user_id):
        user = get_or_404(User.objects, "找不到這位使用者。", pk=user_id)
        data = validated(PasswordResetSerializer, request, context={"user": user})
        user_services.set_password(user=user, password=data["new_password"])
        if user.pk == request.user.pk:
            update_session_auth_hash(request, user)
        return Response({"detail": f"已重設 {user.name} 的密碼。"})
