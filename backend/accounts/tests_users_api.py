"""註冊、個人資料、變更密碼與管理員使用者管理 API 的測試。"""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import Worker, WorkerArea
from trees.models import Zipcode

User = get_user_model()
STRONG = "Tr33s-are-gr3at"


class RegisterApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)

    def csrf(self):
        self.client.get("/api/csrf/")
        return {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}

    def register(self, **body):
        payload = {"name": "新朋友", "email": "New@Example.com", "password": STRONG, **body}
        return self.client.post("/api/auth/register/", payload, format="json", **self.csrf())

    def test_register_creates_general_user_and_logs_in(self):
        res = self.register()
        self.assertEqual(res.status_code, 201, res.content)
        user = User.objects.get()
        self.assertEqual(user.email, "new@example.com")
        self.assertEqual(user.role, "general")
        self.assertEqual(res.json()["user"]["role"], "general")
        self.assertEqual(self.client.get("/api/auth/me/").json()["user"]["email"], "new@example.com")

    def test_cannot_choose_role(self):
        res = self.register(role="admin")
        self.assertEqual(res.status_code, 400)
        self.assertFalse(User.objects.exists())

    def test_duplicate_email_case_insensitive(self):
        User.objects.create_user("new@example.com", STRONG, name="Old")
        res = self.register(email="NEW@example.com")
        self.assertEqual(res.status_code, 400)
        self.assertIn("email", res.json())

    def test_weak_password(self):
        res = self.register(password="12345678")
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.json())

    def test_requires_csrf(self):
        res = self.client.post("/api/auth/register/", {"name": "x", "email": "x@example.com", "password": STRONG},
                               format="json")
        self.assertEqual(res.status_code, 403)

    def test_logged_in_user_cannot_register(self):
        self.register()
        self.assertEqual(self.register(email="other@example.com").status_code, 400)

    @override_settings(REST_FRAMEWORK={
        "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
        "DEFAULT_THROTTLE_RATES": {"register": "2/hour"},
    })
    def test_throttled(self):
        from rest_framework.settings import api_settings
        from rest_framework.throttling import ScopedRateThrottle

        api_settings.reload()
        self.addCleanup(api_settings.reload)
        ScopedRateThrottle.THROTTLE_RATES = api_settings.DEFAULT_THROTTLE_RATES
        self.addCleanup(lambda: setattr(ScopedRateThrottle, "THROTTLE_RATES", api_settings.DEFAULT_THROTTLE_RATES))
        codes = []
        for i in range(3):
            self.client.logout()
            codes.append(self.register(email=f"u{i}@example.com").status_code)
        self.assertEqual(codes, [201, 201, 429])


class ProfileApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("me@example.com", STRONG, name="我")
        User.objects.create_user("taken@example.com", STRONG, name="別人")
        self.client = APIClient()
        self.client.force_login(self.user)

    def test_requires_login(self):
        self.assertEqual(APIClient().get("/api/accounts/me/").status_code, 403)

    def test_update_profile(self):
        res = self.client.patch("/api/accounts/me/", {"name": "新名字", "email": "Me2@Example.com"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.user.refresh_from_db()
        self.assertEqual((self.user.name, self.user.email), ("新名字", "me2@example.com"))

    def test_cannot_change_role_or_taken_email(self):
        self.assertEqual(self.client.patch("/api/accounts/me/", {"role": "admin"}, format="json").status_code, 400)
        res = self.client.patch("/api/accounts/me/", {"email": "TAKEN@example.com"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, "general")

    def test_change_password_keeps_session(self):
        res = self.client.post("/api/accounts/me/password/", {"current_password": "wrong", "new_password": "N3w-pass-word"},
                               format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("current_password", res.json())

        res = self.client.post("/api/accounts/me/password/", {"current_password": STRONG, "new_password": "123"},
                               format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("new_password", res.json())

        res = self.client.post("/api/accounts/me/password/", {"current_password": STRONG, "new_password": "N3w-pass-word"},
                               format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("N3w-pass-word"))
        # 目前的 session 仍有效
        self.assertEqual(self.client.get("/api/auth/me/").json()["user"]["email"], "me@example.com")


class UserManagementApiTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin@example.com", STRONG, name="管理員")
        self.user = User.objects.create_user("user@example.com", STRONG, name="一般人")
        self.client = APIClient()
        self.client.force_login(self.admin)

    def test_only_admin(self):
        client = APIClient()
        client.force_login(self.user)
        self.assertEqual(client.get("/api/accounts/users/").status_code, 403)
        self.assertEqual(client.post("/api/accounts/users/", {}, format="json").status_code, 403)

    def test_list_and_filters(self):
        body = self.client.get("/api/accounts/users/").json()
        self.assertEqual(body["count"], 2)
        rows = self.client.get("/api/accounts/users/", {"role": "general"}).json()["results"]
        self.assertEqual([r["email"] for r in rows], ["user@example.com"])
        rows = self.client.get("/api/accounts/users/", {"search": "一般"}).json()["results"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(self.client.get("/api/accounts/users/", {"role": "boss"}).status_code, 400)

    def test_create_worker_requires_employment_type(self):
        payload = {"name": "工人", "email": "w@example.com", "role": "worker", "password": STRONG}
        res = self.client.post("/api/accounts/users/", payload, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("employment_type", res.json())
        res = self.client.post("/api/accounts/users/", {**payload, "employment_type": "staff"}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["employment_type"], "staff")
        self.assertEqual(Worker.objects.get().area_source, "self")
        self.assertTrue(User.objects.get(email="w@example.com").check_password(STRONG))

    def test_create_requires_password_and_unique_email(self):
        res = self.client.post("/api/accounts/users/", {"name": "x", "email": "USER@example.com", "role": "general",
                                                        "password": STRONG}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("email", res.json())
        res = self.client.post("/api/accounts/users/", {"name": "x", "email": "x@example.com", "role": "general"},
                               format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.json())

    def test_edit_disable_and_promote(self):
        res = self.client.patch(f"/api/accounts/users/{self.user.pk}/", {"account_status": "disabled"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertFalse(APIClient().login(username="user@example.com", password=STRONG))

        res = self.client.patch(f"/api/accounts/users/{self.user.pk}/",
                                {"role": "worker", "employment_type": "contracted"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(Worker.objects.get(pk=self.user.pk).employment_type, "contracted")

        # 已有維護人員資料，不能改回一般使用者
        res = self.client.patch(f"/api/accounts/users/{self.user.pk}/", {"role": "general"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_worker_role_change_keeps_areas(self):
        zipcode = Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        self.client.patch(f"/api/accounts/users/{self.user.pk}/", {"role": "worker", "employment_type": "staff"},
                          format="json")
        WorkerArea.objects.create(user_id=self.user.pk, zipcode=zipcode)
        res = self.client.patch(f"/api/accounts/users/{self.user.pk}/", {"employment_type": "contracted"},
                                format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(WorkerArea.objects.count(), 1)

    def test_admin_cannot_lock_self_out(self):
        for body in ({"role": "general"}, {"account_status": "disabled"}):
            res = self.client.patch(f"/api/accounts/users/{self.admin.pk}/", body, format="json")
            self.assertEqual(res.status_code, 400)
        self.admin.refresh_from_db()
        self.assertEqual((self.admin.role, self.admin.account_status), ("admin", "active"))

    def test_password_not_editable_via_patch(self):
        res = self.client.patch(f"/api/accounts/users/{self.user.pk}/", {"password": "N3w-pass-word"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_reset_password(self):
        res = self.client.post(f"/api/accounts/users/{self.user.pk}/password/", {"new_password": "short"}, format="json")
        self.assertEqual(res.status_code, 400)
        res = self.client.post(f"/api/accounts/users/{self.user.pk}/password/", {"new_password": "N3w-pass-word"},
                               format="json")
        self.assertEqual(res.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("N3w-pass-word"))

    def test_not_found(self):
        self.assertEqual(self.client.get("/api/accounts/users/9999/").status_code, 404)
