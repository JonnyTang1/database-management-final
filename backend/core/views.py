from urllib.parse import urlencode

from django.contrib.auth import authenticate, login, logout
from django.db import connection
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    """Liveness + DB connectivity check."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            db_ok = True
        except Exception:
            db_ok = False
        return Response(
            {"status": "ok" if db_ok else "error", "database": db_ok},
            status=200 if db_ok else 503,
        )


@method_decorator(ensure_csrf_cookie, name="get")
class CsrfView(APIView):
    """Sets the `csrftoken` cookie so the SPA can send X-CSRFToken on unsafe requests."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"detail": "CSRF cookie set"})


def _user_payload(user):
    return {
        "user_id": user.user_id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "account_status": user.account_status,
        "last_login": user.last_login,
        "is_staff": user.is_staff,
    }


class MeView(APIView):
    """GET /api/auth/me/：目前登入的使用者；未登入回傳 user=null（不回 403，方便前端判斷）。"""

    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user
        return Response({"user": _user_payload(user) if user.is_authenticated else None})



@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    """POST /api/auth/login/ {email, password}：以 Django session 登入；停用的帳號無法登入。"""

    permission_classes = [AllowAny]

    def post(self, request):
        user = authenticate(
            request,
            username=request.data.get("email", ""),
            password=request.data.get("password", ""),
        )
        if user is None:
            return Response({"detail": "電子郵件或密碼錯誤"}, status=status.HTTP_400_BAD_REQUEST)
        login(request, user)
        return Response({"user": _user_payload(user)})


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        logout(request)
        return Response({"user": None})


def admin_login_redirect(request):
    """Django 管理後台的登入頁改導向前端的自訂登入頁，登入後再回到 next。"""
    next_url = request.GET.get("next") or "/admin/"
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = "/admin/"
    return redirect(f"/login?{urlencode({'next': next_url})}")
