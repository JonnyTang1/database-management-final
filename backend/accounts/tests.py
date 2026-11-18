from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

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
