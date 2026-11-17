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
        get_user_model().objects.create_user("staff", password="pw", is_staff=True, is_superuser=True)
        self.client.post("/api/auth/login/", {"username": "staff", "password": "pw"}, content_type="application/json")
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_admin_logout_redirects_to_custom_login(self):
        get_user_model().objects.create_user("staff", password="pw", is_staff=True)
        self.client.login(username="staff", password="pw")
        res = self.client.post("/admin/logout/")
        self.assertEqual(res["Location"], "/login")
        self.assertIsNone(self.client.get("/api/auth/me/").json()["user"])
