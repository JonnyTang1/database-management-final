from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client, TestCase

from accounts.models import Worker, WorkerArea
from trees.models import Zipcode

User = get_user_model()


class UserModelTests(TestCase):
    def test_roles_drive_django_flags(self):
        general = User.objects.create_user("a@example.com", "pw", name="一般")
        admin = User.objects.create_superuser("b@example.com", "pw", name="管理")
        self.assertEqual(general.role, "general")
        self.assertFalse(general.is_staff)
        self.assertFalse(general.has_perm("trees.change_tree"))
        self.assertTrue(admin.is_staff and admin.is_superuser)
        self.assertTrue(admin.has_perm("trees.change_tree"))

    def test_disabled_account_cannot_login(self):
        User.objects.create_user("c@example.com", "pw", name="停用", account_status="disabled")
        res = self.client.post(
            "/api/auth/login/", {"email": "c@example.com", "password": "pw"}, content_type="application/json"
        )
        self.assertEqual(res.status_code, 400)

    def test_login_returns_profile(self):
        User.objects.create_user("d@example.com", "pw", name="小明", role="worker")
        res = self.client.post(
            "/api/auth/login/", {"email": "d@example.com", "password": "pw"}, content_type="application/json"
        )
        self.assertEqual(res.status_code, 200)
        user = res.json()["user"]
        self.assertEqual((user["name"], user["role"], user["is_staff"]), ("小明", "worker", False))

    def test_invalid_role_rejected_by_db(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("e@example.com", "pw", name="x", role="boss")


class UserAuthenticationAndPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.general = User.objects.create_user("general@example.com", "correct-password", name="General")
        cls.worker = User.objects.create_user("worker@example.com", "correct-password", name="Worker", role="worker")
        cls.disabled = User.objects.create_user(
            "disabled@example.com", "correct-password", name="Disabled", account_status="disabled"
        )
        cls.admin = User.objects.create_superuser("admin@example.com", "correct-password", name="Admin")

    def login(self, email, password="correct-password", **extra):
        return self.client.post(
            "/api/auth/login/", {"email": email, "password": password, **extra}, content_type="application/json"
        )

    def test_login_me_and_logout_keep_existing_response_contract(self):
        self.assertEqual(self.client.get("/api/auth/me/").json(), {"user": None})
        response = self.login(self.general.email)
        expected_user = {
            "user_id": self.general.pk,
            "name": self.general.name,
            "email": self.general.email,
            "role": "general",
            "is_staff": False,
        }
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"user": expected_user})
        self.assertEqual(self.client.get("/api/auth/me/").json(), {"user": expected_user})
        self.assertEqual(self.client.post("/api/auth/logout/").json(), {"user": None})
        self.assertEqual(self.client.get("/api/auth/me/").json(), {"user": None})

    def test_login_requires_csrf_and_accepts_existing_frontend_flow(self):
        client = Client(enforce_csrf_checks=True)
        credentials = {"email": self.general.email, "password": "correct-password"}
        response = client.post("/api/auth/login/", credentials, content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(client.get("/api/auth/me/").json(), {"user": None})

        csrf_response = client.get("/api/csrf/")
        self.assertEqual(csrf_response.status_code, 200)
        token = client.cookies["csrftoken"].value
        response = client.post(
            "/api/auth/login/", credentials, content_type="application/json", HTTP_X_CSRFTOKEN=token
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["user_id"], self.general.pk)

    def test_invalid_credentials_and_disabled_account_do_not_start_session(self):
        for email, password in (
            (self.general.email, "wrong-password"),
            (self.disabled.email, "correct-password"),
            ("unknown@example.com", "correct-password"),
        ):
            with self.subTest(email=email):
                response = self.login(email, password)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"detail": "電子郵件或密碼錯誤"})
                self.assertEqual(self.client.get("/api/auth/me/").json(), {"user": None})

    def test_disabling_account_invalidates_existing_session(self):
        self.assertEqual(self.login(self.general.email).status_code, 200)
        self.general.account_status = User.AccountStatus.DISABLED
        self.general.save(update_fields=["account_status"])
        self.assertEqual(self.client.get("/api/auth/me/").json(), {"user": None})
        self.assertEqual(self.login(self.general.email).status_code, 400)

    def test_non_admin_roles_cannot_grant_themselves_admin_access(self):
        for user in (self.general, self.worker):
            with self.subTest(role=user.role):
                response = self.login(user.email, role="admin", is_staff=True, is_superuser=True)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["user"]["role"], user.role)
                self.assertFalse(response.json()["user"]["is_staff"])
                self.assertFalse(user.is_superuser)
                self.assertFalse(user.has_perm("accounts.change_user"))
                self.assertFalse(user.has_module_perms("accounts"))

                response = self.client.post(
                    f"/admin/accounts/user/{user.pk}/change/",
                    {"email": user.email, "name": user.name, "role": "admin", "account_status": "active"},
                )
                self.assertEqual(response.status_code, 302)
                user.refresh_from_db()
                self.assertNotEqual(user.role, User.Role.ADMIN)
                self.assertFalse(user.is_staff)
                self.client.post("/api/auth/logout/")

    def test_admin_permissions_require_active_account(self):
        self.assertTrue(self.admin.has_perm("accounts.change_user"))
        self.assertTrue(self.admin.has_module_perms("accounts"))
        self.admin.account_status = User.AccountStatus.DISABLED
        self.admin.save(update_fields=["account_status"])
        self.assertFalse(self.admin.is_active)
        self.assertFalse(self.admin.has_perm("accounts.change_user"))
        self.assertFalse(self.admin.has_module_perms("accounts"))
        self.assertEqual(self.login(self.admin.email).status_code, 400)

    def test_invalid_account_status_rejected_by_db(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("invalid@example.com", "pw", name="Invalid", account_status="unknown")


class WorkerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("w@example.com", "pw", name="工", role="worker")
        self.admin = User.objects.create_superuser("adm@example.com", "pw", name="管")
        self.zip = Zipcode.objects.create(zipcode="10001", borough="Manhattan")

    def test_worker_area_composite_pk(self):
        worker = Worker.objects.create(user=self.user, employment_type="staff")
        WorkerArea.objects.create(user=worker, zipcode=self.zip)
        self.assertEqual(list(worker.areas.values_list("zipcode", flat=True)), ["10001"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkerArea.objects.create(user=worker, zipcode=self.zip)

    def test_self_area_must_not_have_setter(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Worker.objects.create(user=self.user, employment_type="staff", area_source="self", area_set_by=self.admin)
        Worker.objects.create(user=self.user, employment_type="staff", area_source="admin", area_set_by=self.admin)
