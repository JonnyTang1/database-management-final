from datetime import timedelta
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, connection, transaction
from django.test import Client, RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Worker, WorkerArea
from trees.models import Zipcode

User = get_user_model()


class WorkerAdminDeletionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("delete-admin@example.com", "pw", name="Admin")
        cls.user = User.objects.create_user("delete-worker@example.com", "pw", name="Worker", role="worker")
        cls.worker = Worker.objects.create(user=cls.user, employment_type="staff")
        cls.general = User.objects.create_user("delete-general@example.com", "pw", name="General")
        Zipcode.objects.create(zipcode="10001", borough="Manhattan")
        Zipcode.objects.create(zipcode="11201", borough="Brooklyn")

    def setUp(self):
        self.client.force_login(self.admin)
        self.area_url = reverse("worker-area", args=[self.user.pk])
        response = self.client.put(self.area_url, {"zipcodes": ["10001"]}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.worker.refresh_from_db()
        self.set_at = self.worker.area_set_at

    def assert_worker_unchanged(self):
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.area_source, Worker.AreaSource.ADMIN)
        self.assertEqual(self.worker.area_set_by_id, self.admin.pk)
        self.assertEqual(self.worker.area_set_at, self.set_at)
        self.assertEqual(list(self.worker.areas.values_list("zipcode_id", flat=True)), ["10001"])

    def test_worker_single_and_bulk_deletion_are_denied(self):
        url = reverse("admin:accounts_worker_delete", args=[self.user.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 403)
        request = RequestFactory().get("/")
        request.user = self.admin
        self.assertNotIn("delete_selected", admin.site._registry[Worker].get_actions(request))
        self.client.post(reverse("admin:accounts_worker_changelist"), {
            "action": "delete_selected", "_selected_action": [str(self.user.pk)], "post": "yes",
        })
        self.assert_worker_unchanged()

    def test_worker_user_single_and_mixed_bulk_deletion_are_denied(self):
        url = reverse("admin:accounts_user_delete", args=[self.user.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 403)
        self.client.post(reverse("admin:accounts_user_changelist"), {
            "action": "delete_selected", "_selected_action": [str(self.user.pk), str(self.general.pk)], "post": "yes",
        })
        self.assertTrue(User.objects.filter(pk=self.general.pk).exists())
        self.assert_worker_unchanged()

    def test_user_admin_deletion_hooks_defend_against_worker_cascade(self):
        request = RequestFactory().post("/")
        request.user = self.admin
        user_admin = admin.site._registry[User]
        with self.assertRaises(PermissionDenied):
            user_admin.delete_model(request, self.user)
        with self.assertRaises(PermissionDenied):
            user_admin.delete_queryset(request, User.objects.filter(pk__in=[self.user.pk, self.general.pk]))
        self.assertTrue(User.objects.filter(pk=self.general.pk).exists())
        self.assert_worker_unchanged()

    def test_users_without_worker_can_be_deleted_individually_and_in_bulk(self):
        other = User.objects.create_user("delete-other@example.com", "pw", name="Other")
        third = User.objects.create_user("delete-third@example.com", "pw", name="Third")
        url = reverse("admin:accounts_user_delete", args=[self.general.pk])
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 302)
        response = self.client.post(reverse("admin:accounts_user_changelist"), {
            "action": "delete_selected", "_selected_action": [str(other.pk), str(third.pk)], "post": "yes",
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(User.objects.filter(pk__in=[self.general.pk, other.pk, third.pk]).exists())
        self.assert_worker_unchanged()

    def test_failed_deletion_keeps_admin_reassignment_and_worker_lock(self):
        self.client.post(reverse("admin:accounts_user_delete", args=[self.user.pk]), {"post": "yes"})
        response = self.client.put(self.area_url, {"zipcodes": ["11201"]}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.client.force_login(self.user)
        response = self.client.put(reverse("my-area"), {"zipcodes": ["10001"]},
                                   content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.area_source, Worker.AreaSource.ADMIN)
        self.assertEqual(self.worker.area_set_by_id, self.admin.pk)
        self.assertEqual(list(self.worker.areas.values_list("zipcode_id", flat=True)), ["11201"])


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
            "account_status": "active",
            "is_staff": False,
        }
        self.assertEqual(response.status_code, 200)
        self.general.refresh_from_db()
        expected_user["last_login"] = response.json()["user"]["last_login"]
        self.assertIsNotNone(expected_user["last_login"])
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


class WorkerAreaApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("worker-api@example.com", "pw", name="Worker", role="worker")
        cls.other = User.objects.create_user("other-api@example.com", "pw", name="Other", role="worker")
        cls.no_profile = User.objects.create_user("no-profile@example.com", "pw", name="No profile", role="worker")
        cls.general = User.objects.create_user("general-api@example.com", "pw", name="General")
        cls.admin = User.objects.create_superuser("admin-api@example.com", "pw", name="Admin")
        cls.worker = Worker.objects.create(user=cls.user, employment_type="staff")
        cls.other_worker = Worker.objects.create(user=cls.other, employment_type="contracted")
        for zipcode, borough in (("10001", "Manhattan"), ("11201", "Brooklyn"), ("00501", "Manhattan")):
            Zipcode.objects.create(zipcode=zipcode, borough=borough)

    def setUp(self):
        self.client.force_login(self.user)
        self.my_info = reverse("my-area")
        self.my_areas = reverse("my-area")
        self.worker_info = reverse("worker-detail", args=[self.user.pk])
        self.worker_areas = reverse("worker-area", args=[self.user.pk])

    def put_areas(self, url, data, client=None):
        return (client or self.client).put(url, data, content_type="application/json")

    def test_worker_queries_own_profile_and_areas(self):
        WorkerArea.objects.create(user=self.worker, zipcode_id="11201")
        WorkerArea.objects.create(user=self.worker, zipcode_id="10001")
        response = self.client.get(self.my_info)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"user_id": self.user.pk, "name": "Worker", "email": self.user.email, "employment_type": "staff",
             "area_source": "self", "area_set_by": None, "area_set_by_name": None, "area_set_at": None,
             "zipcodes": ["10001", "11201"], "open_assignments": 0},
        )
        self.assertEqual(self.client.get(self.my_areas).json(), response.json())

    def test_admin_rejects_worker_profile_for_non_worker_role(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("admin:accounts_worker_add"),
                                    {"user": self.general.pk, "employment_type": "staff"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("user", response.context["adminform"].form.errors)
        self.assertFalse(Worker.objects.filter(pk=self.general.pk).exists())
        response = self.client.post(reverse("admin:accounts_worker_add"),
                                    {"user": self.no_profile.pk, "employment_type": "staff"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Worker.objects.filter(pk=self.no_profile.pk).exists())

    def test_admin_cannot_change_role_away_from_existing_worker(self):
        from accounts.admin import UserChangeForm

        form = UserChangeForm(instance=self.user, data={
            "email": self.user.email, "name": self.user.name, "role": "general",
            "account_status": "active", "password": self.user.password,
        })
        self.assertFalse(form.is_valid())
        self.assertIn("role", form.errors)

    def test_admin_cannot_reassign_worker_primary_key(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("admin:accounts_worker_change", args=[self.user.pk]),
                                    {"user": self.other.pk, "employment_type": "staff"})
        self.assertEqual(response.status_code, 302)
        self.worker.refresh_from_db()
        self.other_worker.refresh_from_db()
        self.assertEqual(self.worker.user_id, self.user.pk)
        self.assertEqual(self.other_worker.employment_type, "contracted")

    def test_worker_sets_then_replaces_own_areas(self):
        response = self.put_areas(self.my_areas, {"zipcodes": ["11201", "00501"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["zipcodes"], ["00501", "11201"])
        self.assertEqual(response.json()["area_source"], "self")
        self.assertIsNone(response.json()["area_set_by"])
        self.assertIsNotNone(response.json()["area_set_at"])

        previous = timezone.now() - timedelta(days=1)
        Worker.objects.filter(pk=self.user.pk).update(area_set_at=previous)
        response = self.put_areas(self.my_areas, {"zipcodes": ["10001"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["zipcodes"], ["10001"])
        self.worker.refresh_from_db()
        self.assertGreater(self.worker.area_set_at, previous)
        self.assertEqual(self.worker.area_source, "self")
        self.assertIsNone(self.worker.area_set_by)
        self.assertEqual(list(self.worker.areas.values_list("zipcode_id", flat=True)), ["10001"])

    def test_area_update_query_count_does_not_grow_per_zipcode(self):
        codes = [f"{number:05d}" for number in range(20001, 20011)]
        Zipcode.objects.bulk_create([Zipcode(zipcode=code, borough="Queens") for code in codes])
        with CaptureQueriesContext(connection) as one:
            self.assertEqual(self.put_areas(self.my_areas, {"zipcodes": ["10001"]}).status_code, 200)
        with CaptureQueriesContext(connection) as many:
            self.assertEqual(self.put_areas(self.my_areas, {"zipcodes": codes}).status_code, 200)
        self.assertEqual(len(one), len(many))
        print(f"\nWORKER_AREA_QUERY_COUNT: one={len(one)}, many={len(many)}", flush=True)

    def test_admin_assigns_and_reassigns_area_and_locks_worker(self):
        WorkerArea.objects.create(user=self.worker, zipcode_id="10001")
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.worker_info).status_code, 200)
        self.assertEqual(self.client.get(self.worker_areas).json()["zipcodes"], ["10001"])
        response = self.put_areas(self.worker_areas, {"zipcodes": ["11201", "00501"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["zipcodes"], ["00501", "11201"])
        self.assertEqual(response.json()["area_source"], "admin")
        self.assertEqual(response.json()["area_set_by"], self.admin.pk)
        self.assertIsNotNone(response.json()["area_set_at"])

        response = self.put_areas(self.worker_areas, {"zipcodes": ["10001"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["zipcodes"], ["10001"])
        self.assertEqual(response.json()["area_set_by"], self.admin.pk)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.my_areas).json()["area_source"], "admin")
        self.assertEqual(self.put_areas(self.my_areas, {"zipcodes": ["11201"]}).status_code, 403)
        self.assertEqual(self.put_areas(self.my_areas, {"zipcodes": ["11201"], "area_source": "self"}).status_code, 403)
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.area_source, "admin")
        self.assertEqual(self.worker.area_set_by_id, self.admin.pk)
        self.assertEqual(list(self.worker.areas.values_list("zipcode_id", flat=True)), ["10001"])

    def test_unauthorized_roles_and_other_worker_cannot_access(self):
        other_url = reverse("worker-area", args=[self.other.pk])
        self.assertEqual(self.client.get(other_url).status_code, 403)
        self.assertEqual(self.put_areas(other_url, {"zipcodes": ["10001"]}).status_code, 403)
        self.client.force_login(self.general)
        for url in (self.my_info, self.my_areas, self.worker_info, self.worker_areas):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.put_areas(self.my_areas, {"zipcodes": ["10001"]}).status_code, 403)
        self.assertEqual(self.put_areas(self.worker_areas, {"zipcodes": ["10001"]}).status_code, 403)
        self.assertFalse(self.worker.areas.exists())
        self.assertFalse(self.other_worker.areas.exists())

    def test_unknown_worker_and_missing_profile_return_404(self):
        self.client.force_login(self.admin)
        url = reverse("worker-area", args=[999999])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.put_areas(url, {"zipcodes": ["10001"]}).status_code, 404)
        self.client.force_login(self.no_profile)
        self.assertEqual(self.client.get(self.my_info).status_code, 404)
        self.assertEqual(self.put_areas(self.my_areas, {"zipcodes": ["10001"]}).status_code, 404)

    def test_invalid_input_and_server_controlled_fields_are_rejected(self):
        WorkerArea.objects.create(user=self.worker, zipcode_id="10001")
        cases = [
            {"zipcodes": []},
            {"zipcodes": ["99999"]},
            {"zipcodes": ["10001", "10001"]},
            {"zipcodes": [10001]},
            {"zipcodes": ["11201"], "user_id": self.other.pk},
            {"zipcodes": ["11201"], "area_source": "admin"},
            {"zipcodes": ["11201"], "area_set_by": self.admin.pk},
            {"zipcodes": ["11201"], "area_set_at": "2026-01-01T00:00:00Z"},
        ]
        for data in cases:
            with self.subTest(data=data):
                response = self.put_areas(self.my_areas, data)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json())
                self.worker.refresh_from_db()
                self.assertEqual(self.worker.area_source, "self")
                self.assertIsNone(self.worker.area_set_by)
                self.assertIsNone(self.worker.area_set_at)
                self.assertEqual(list(self.worker.areas.values_list("zipcode_id", flat=True)), ["10001"])

    def test_database_failure_rolls_back_replacement_and_metadata(self):
        WorkerArea.objects.create(user=self.worker, zipcode_id="10001")
        self.client.force_login(self.admin)
        with patch.object(Worker, "save", side_effect=RuntimeError("simulated database error")):
            with self.assertRaises(RuntimeError):
                self.put_areas(self.worker_areas, {"zipcodes": ["11201", "00501"]})
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.area_source, "self")
        self.assertIsNone(self.worker.area_set_by)
        self.assertIsNone(self.worker.area_set_at)
        self.assertEqual(list(self.worker.areas.values_list("zipcode_id", flat=True)), ["10001"])

    def test_admin_site_cannot_change_area_metadata_outside_api(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.put_areas(self.worker_areas, {"zipcodes": ["10001"]}).status_code, 200)
        self.worker.refresh_from_db()
        assigned_at = self.worker.area_set_at
        url = reverse("admin:accounts_worker_change", args=[self.user.pk])
        response = self.client.post(
            url,
            {"user": self.user.pk, "employment_type": "staff", "area_source": "self", "area_set_by": "",
             "area_set_at": ""},
        )
        self.assertEqual(response.status_code, 302)
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.area_source, "admin")
        self.assertEqual(self.worker.area_set_by_id, self.admin.pk)
        self.assertEqual(self.worker.area_set_at, assigned_at)
        self.assertEqual(list(self.worker.areas.values_list("zipcode_id", flat=True)), ["10001"])

    def test_anonymous_and_disabled_sessions_cannot_read_or_update(self):
        self.client.logout()
        for url in (self.my_info, self.my_areas, self.worker_info, self.worker_areas):
            with self.subTest(user="anonymous", url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.put_areas(self.my_areas, {"zipcodes": ["10001"]}).status_code, 403)
        self.client.force_login(self.user)
        self.user.account_status = "disabled"
        self.user.save(update_fields=["account_status"])
        self.assertEqual(self.client.get(self.my_areas).status_code, 403)
        self.assertEqual(self.put_areas(self.my_areas, {"zipcodes": ["10001"]}).status_code, 403)

    def test_session_updates_require_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(self.put_areas(self.my_areas, {"zipcodes": ["10001"]}, client).status_code, 403)
        client.get("/api/csrf/")
        response = client.put(
            self.my_areas, {"zipcodes": ["10001"]}, content_type="application/json",
            HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["zipcodes"], ["10001"])
