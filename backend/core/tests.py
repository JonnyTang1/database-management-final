from django.contrib.auth import get_user_model
from django.test import TestCase


class AdminLoginRedirectTests(TestCase):
    def test_admin_requires_login_via_custom_page(self):
        res = self.client.get("/admin/")
        self.assertEqual(res.status_code, 302)
        # /admin/ → /admin/login/?next=/admin/ → /login?next=/admin/
        res = self.client.get(res["Location"])
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res["Location"], "/login?next=%2Fadmin%2F")

    def test_external_next_is_ignored(self):
        res = self.client.get("/admin/login/", {"next": "https://evil.example.com/"})
        self.assertEqual(res["Location"], "/login?next=%2Fadmin%2F")

    def test_staff_session_from_custom_login_opens_admin(self):
        get_user_model().objects.create_superuser("admin@example.com", password="pw", name="管理員")
        self.client.post(
            "/api/auth/login/", {"email": "admin@example.com", "password": "pw"}, content_type="application/json"
        )
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_admin_logout_redirects_to_custom_login(self):
        get_user_model().objects.create_superuser("admin@example.com", password="pw", name="管理員")
        self.client.login(username="admin@example.com", password="pw")
        res = self.client.post("/admin/logout/")
        self.assertEqual(res["Location"], "/login")
        self.assertIsNone(self.client.get("/api/auth/me/").json()["user"])


class AdminPagesTests(TestCase):
    """每個註冊到管理後台的資料表，列表頁與新增頁都能正常開啟。"""

    def test_all_admin_pages_render(self):
        from django.contrib import admin

        get_user_model().objects.create_superuser("admin@example.com", password="pw", name="管理員")
        self.client.login(username="admin@example.com", password="pw")
        for model in admin.site._registry:
            opts = model._meta
            for page in ("changelist", "add"):
                url = f"/admin/{opts.app_label}/{opts.model_name}/" + ("add/" if page == "add" else "")
                with self.subTest(url=url):
                    self.assertEqual(self.client.get(url).status_code, 200)
