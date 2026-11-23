import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User, Worker, WorkerArea
from adoptions.models import Adoption, AdoptionApplication
from trees.models import Tree, Zipcode

from .models import Assignment, IssueTicket, MaintResult

MEDIA = tempfile.mkdtemp()


def img(name="a.jpg"):
    return SimpleUploadedFile(name, b"\xff\xd8\xff fake jpeg", content_type="image/jpeg")


@override_settings(MEDIA_ROOT=MEDIA)
class TicketFlowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.zip = Zipcode.objects.create(zipcode="10001", borough="Manhattan")
        Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        self.tree = Tree.objects.create(tree_id=1, zipcode=self.zip, address="1 A St", latitude=40.1, longitude=-73.1)
        self.tree2 = Tree.objects.create(tree_id=2, zipcode_id="11201", address="2 B St", latitude=40.2, longitude=-73.2)
        self.admin = User.objects.create_superuser("adm@t.io", "pw", name="管理")
        self.worker = User.objects.create_user("w@t.io", "pw", name="工", role="worker")
        WorkerArea.objects.create(user=Worker.objects.create(user=self.worker, employment_type="staff"), zipcode=self.zip)
        self.user = User.objects.create_user("u@t.io", "pw", name="民眾")
        self.other = User.objects.create_user("o@t.io", "pw", name="路人")
        self.adopter = User.objects.create_user("ad@t.io", "pw", name="認養人")
        app = AdoptionApplication.objects.create(user=self.adopter, tree=self.tree, status="approved")
        Adoption.objects.create(application=app)

    def client_for(self, user=None):
        c = APIClient()
        if user:
            c.force_authenticate(user)
        return c

    def report(self, user=None, **extra):
        data = {"tree_id": self.tree.tree_id, "issue_type": "枝條斷裂", "description": "斷了", **extra}
        return self.client_for(user).post("/api/tickets/", data, format="multipart")

    # ---------------------------------------------------------------- 回報
    def test_named_report_with_photos(self):
        res = self.report(self.user, photos=[img("a.jpg"), img("b.png")])
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["progress"], "pending_review")
        self.assertEqual(len(res.data["photos"]), 2)
        self.assertTrue(res.data["photos"][0].startswith("/media/tickets/"))
        t = IssueTicket.objects.get()
        self.assertEqual((t.reporter, t.ticket_type, t.status), (self.user, "report", "submitted"))

    def test_anonymous_report(self):
        res = self.report(None)
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data["is_anonymous"])
        res = self.report(self.user, is_anonymous="true")
        self.assertTrue(res.data["is_anonymous"])
        self.assertEqual(IssueTicket.objects.filter(reporter__isnull=True).count(), 2)
        self.assertEqual(self.client_for(self.user).get("/api/tickets/mine/").data, [])

    def test_report_validation(self):
        self.assertEqual(self.report(self.user, photos=[img("x.exe")]).status_code, 400)
        self.assertEqual(self.report(self.user, tree_id=999).status_code, 400)
        self.tree.is_active = False
        self.tree.save()
        self.assertEqual(self.report(self.user).status_code, 400)
        self.assertEqual(IssueTicket.objects.count(), 0)

    def test_detail_permissions(self):
        tid = self.report(self.user).data["ticket_id"]
        self.assertEqual(self.client_for(self.user).get(f"/api/tickets/{tid}/").status_code, 200)
        self.assertEqual(self.client_for(self.other).get(f"/api/tickets/{tid}/").status_code, 403)
        self.assertEqual(self.client_for(None).get(f"/api/tickets/{tid}/").status_code, 403)
        self.assertNotIn("reporter", self.client_for(self.user).get(f"/api/tickets/{tid}/").data)
        self.assertEqual(self.client_for(self.admin).get(f"/api/tickets/{tid}/").data["reporter"]["user_id"], self.user.user_id)
        self.assertEqual(self.client_for(self.user).get("/api/tickets/").status_code, 403)

    # ---------------------------------------------------------------- 完整流程
    def test_full_flow(self):
        admin, worker = self.client_for(self.admin), self.client_for(self.worker)
        tid = self.report(self.user).data["ticket_id"]

        # 未受理不能分派
        due = (timezone.localdate() + timedelta(days=7)).isoformat()
        res = admin.post(f"/api/tickets/{tid}/assignments/", {"assignee_id": self.worker.user_id, "due_date": due})
        self.assertEqual(res.status_code, 400)

        res = admin.post(f"/api/tickets/{tid}/review/", {"decision": "accept"})
        self.assertEqual(res.data["progress"], "awaiting_assignment")
        self.assertEqual(admin.post(f"/api/tickets/{tid}/review/", {"decision": "reject"}).status_code, 400)

        cand = admin.get(f"/api/tickets/{tid}/candidates/").data
        self.assertEqual([u["user_id"] for u in cand["adopters"]], [self.adopter.user_id])
        self.assertEqual([u["user_id"] for u in cand["workers"]], [self.worker.user_id])

        # 一般路人不能被分派；認養人可以
        res = admin.post(f"/api/tickets/{tid}/assignments/", {"assignee_id": self.other.user_id, "due_date": due})
        self.assertEqual(res.status_code, 400)
        res = admin.post(f"/api/tickets/{tid}/assignments/", {"assignee_id": self.adopter.user_id, "due_date": due})
        self.assertEqual(res.status_code, 201)
        old_aid = res.data["assignments"][0]["assignment_id"]
        # 改派給維護人員
        res = admin.post(f"/api/tickets/{tid}/assignments/", {"assignee_id": self.worker.user_id, "due_date": due})
        self.assertEqual(res.data["progress"], "in_progress")
        aid = res.data["assignments"][-1]["assignment_id"]

        # 舊分派不能再回報
        today = timezone.localdate().isoformat()
        res = self.client_for(self.adopter).post(
            f"/api/assignments/{old_aid}/results/", {"work_date": today, "content": "x"}, format="multipart"
        )
        self.assertEqual(res.status_code, 400)
        mine = self.client_for(self.adopter).get("/api/assignments/mine/?active=true").data
        self.assertEqual(mine, [])

        mine = worker.get("/api/assignments/mine/?active=true").data
        self.assertEqual([a["assignment_id"] for a in mine], [aid])
        self.assertEqual(self.client_for(self.other).get(f"/api/assignments/{aid}/").status_code, 403)
        # 別人不能幫忙回報
        res = self.client_for(self.other).post(f"/api/assignments/{aid}/results/", {"work_date": today, "content": "x"})
        self.assertEqual(res.status_code, 403)

        res = worker.post(
            f"/api/assignments/{aid}/results/",
            {"work_date": today, "content": "已修剪", "photos": [img()]},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.data)
        rid1 = res.data["result_id"]
        self.assertEqual(len(res.data["photos"]), 1)
        # 待檢查時不能重複送
        res = worker.post(f"/api/assignments/{aid}/results/", {"work_date": today, "content": "again"})
        self.assertEqual(res.status_code, 400)

        # 結果未通過不能結案
        self.assertEqual(admin.post(f"/api/tickets/{tid}/resolve/").status_code, 400)
        self.assertEqual(len(admin.get("/api/results/?status=pending").data), 1)

        res = admin.post(f"/api/results/{rid1}/review/", {"status": "need_more"})
        self.assertEqual(res.status_code, 400)  # 需填意見
        res = admin.post(f"/api/results/{rid1}/review/", {"status": "need_more", "review_comment": "請補照片"})
        self.assertEqual(res.data["status"], "need_more")
        self.assertEqual(admin.get(f"/api/tickets/{tid}/").data["progress"], "need_more")
        # 回報人看不到未通過的結果
        self.assertEqual(self.client_for(self.user).get(f"/api/tickets/{tid}/").data["results"], [])

        res = worker.post(f"/api/assignments/{aid}/results/", {"work_date": today, "content": "補件"}, format="json")
        rid2 = res.data["result_id"]
        admin.post(f"/api/results/{rid2}/review/", {"status": "approved"})
        self.assertEqual(admin.get(f"/api/tickets/{tid}/").data["progress"], "result_approved")

        res = admin.post(f"/api/tickets/{tid}/resolve/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["progress"], "completed")
        self.assertIsNotNone(res.data["resolved_at"])

        reporter_view = self.client_for(self.user).get(f"/api/tickets/{tid}/").data
        self.assertEqual([r["result_id"] for r in reporter_view["results"]], [rid2])
        self.assertNotIn("review_comment", reporter_view["results"][0])
        self.assertEqual(self.client_for(self.user).get("/api/tickets/mine/").data[0]["progress"], "completed")

        # 結案後不能再分派或回報
        res = admin.post(f"/api/tickets/{tid}/assignments/", {"assignee_id": self.worker.user_id, "due_date": due})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(admin.post(f"/api/tickets/{tid}/resolve/").status_code, 400)
        self.assertEqual(MaintResult.objects.count(), 2)
        self.assertEqual(Assignment.objects.count(), 2)

    def test_scheduled_and_filters(self):
        admin = self.client_for(self.admin)
        res = admin.post("/api/tickets/scheduled/", {"tree_ids": [1, 2, 1]}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(len(res.data), 2)
        self.assertTrue(all(t["ticket_type"] == "scheduled" and t["status"] == "accepted" for t in res.data))
        self.assertTrue(all(t["reporter"] is None and not t["is_anonymous"] for t in res.data))
        self.assertEqual(admin.post("/api/tickets/scheduled/", {"tree_ids": [1, 99]}, format="json").status_code, 400)
        self.assertEqual(self.client_for(self.worker).post("/api/tickets/scheduled/", {"tree_ids": [1]}).status_code, 403)

        self.report(self.user)
        self.assertEqual(len(admin.get("/api/tickets/").data), 3)
        self.assertEqual(len(admin.get("/api/tickets/?ticket_type=scheduled").data), 2)
        self.assertEqual(len(admin.get("/api/tickets/?zipcode=11201").data), 1)
        self.assertEqual(len(admin.get("/api/tickets/?progress=awaiting_assignment").data), 2)
        self.assertEqual(len(admin.get("/api/tickets/?resolved=true").data), 0)

    def test_due_date_in_past_rejected(self):
        admin = self.client_for(self.admin)
        tid = admin.post("/api/tickets/scheduled/", {"tree_ids": [2]}, format="json").data[0]["ticket_id"]
        past = (timezone.localdate() - timedelta(days=1)).isoformat()
        res = admin.post(f"/api/tickets/{tid}/assignments/", {"assignee_id": self.worker.user_id, "due_date": past})
        self.assertEqual(res.status_code, 400)
        # 認養人只能處理自己認養的樹（tree2 沒有被他認養）
        res = admin.post(
            f"/api/tickets/{tid}/assignments/",
            {"assignee_id": self.adopter.user_id, "due_date": timezone.localdate().isoformat()},
        )
        self.assertEqual(res.status_code, 400)
