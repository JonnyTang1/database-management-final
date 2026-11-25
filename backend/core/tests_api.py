"""儀表板、照片上傳與示範資料的測試。

示範資料（seed_demo）與前端 mock 模式相同，下列預期值即為前端 mock server 對同一份資料
計算出的結果，用來確認後端與前端 mock 的行為一致。
"""

import shutil
import tempfile
from io import StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from trees.models import Tree

MEDIA = tempfile.mkdtemp()


class SeededTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())

    def client_for(self, email):
        client = APIClient()
        client.force_authenticate(User.objects.get(email=email))
        return client


class SeedDemoTests(SeededTestCase):
    def test_loads_all_tables_and_logins_work(self):
        self.assertEqual(Tree.objects.count(), 25)
        client = APIClient()
        res = client.post("/api/auth/login/", {"email": "admin@example.com", "password": "demo1234"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["user"]["role"], "admin")

    def test_refuses_to_load_twice_without_flush(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())
        call_command("seed_demo", "--flush", stdout=StringIO())
        self.assertEqual(Tree.objects.count(), 25)


class DashboardTests(SeededTestCase):
    def dashboard(self, email):
        res = self.client_for(email).get("/api/dashboard/")
        self.assertEqual(res.status_code, 200)
        return res.json()

    def test_general_user(self):
        data = self.dashboard("ming@example.com")
        self.assertEqual(data["general"], {
            "my_tickets": 2, "my_open_tickets": 1, "my_adoptions": 2, "my_pending_logs": 1,
            "my_tasks": 0, "my_wishes": 2, "net_points": 50,
        })
        self.assertIsNone(data["worker"])
        self.assertIsNone(data["admin"])

    def test_worker(self):
        data = self.dashboard("meiling@example.com")
        self.assertEqual(data["worker"], {
            "open_tasks": 2, "overdue_tasks": 1, "need_more_results": 1, "planting_tasks": 0,
            "area_count": 3, "area_source": "admin",
        })
        self.assertEqual(data["general"]["my_tasks"], 2)
        self.assertEqual(self.dashboard("zhihao@example.com")["worker"]["planting_tasks"], 1)

    def test_admin(self):
        self.assertEqual(self.dashboard("admin@example.com")["admin"], {
            "pending_tickets": 3, "unassigned_tickets": 0, "pending_results": 1, "pending_applications": 3,
            "pending_logs": 2, "pending_wishes": 2, "overdue_assignments": 1, "active_adoptions": 3,
            "active_trees": 24,
        })

    def test_requires_login(self):
        self.assertEqual(APIClient().get("/api/dashboard/").status_code, 403)


@override_settings(MEDIA_ROOT=MEDIA)
class UploadTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(User.objects.create_user("u@t.io", "pw", name="U"))

    def upload(self, name, category="tickets"):
        file = SimpleUploadedFile(name, b"\xff\xd8\xff fake", content_type="image/jpeg")
        return self.client.post("/api/uploads/", {"file": file, "category": category}, format="multipart")

    def test_upload_returns_media_url(self):
        res = self.upload("a.JPG")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertRegex(res.json()["photo_url"], r"^/media/uploads/tickets/\d{4}/\d{2}/[0-9a-f]{32}\.jpg$")

    def test_rejects_bad_files(self):
        self.assertEqual(self.upload("a.exe").status_code, 400)
        self.assertEqual(self.client.post("/api/uploads/", {}, format="multipart").status_code, 400)

    def test_guest_upload_is_limited_to_ticket_photos(self):
        guest = APIClient()
        file = SimpleUploadedFile("a.png", b"\x89PNG fake", content_type="image/png")
        res = guest.post("/api/uploads/", {"file": file, "category": "logs"}, format="multipart")
        self.assertEqual(res.status_code, 200)
        self.assertIn("/uploads/tickets/", res.json()["photo_url"])
