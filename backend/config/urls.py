from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import include, path

from core.views import admin_login_redirect

admin.site.site_header = "路樹維護系統 管理後台"
admin.site.site_title = "路樹維護系統"
admin.site.index_title = "資料管理"

urlpatterns = [
    # 管理後台的登入 / 登出統一使用前端的自訂登入頁（/login），須放在 admin.site.urls 之前
    path("admin/login/", admin_login_redirect, name="admin-login-redirect"),
    path("admin/logout/", LogoutView.as_view(next_page="/login"), name="admin-logout"),
    path("admin/", admin.site.urls),
    path("api/", include("core.urls")),
    path("api/adoptions/", include("adoptions.urls")),
    path("api/wishes/", include("wishes.urls")),
]
