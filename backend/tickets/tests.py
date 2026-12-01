"""問題案件 / 分派 / 維護結果 API 的測試（端點與 docs/frontend-api.md §5、§6 一致）。

執行：cd backend && DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py test tickets
"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User, Worker, WorkerArea
from adoptions.models import Adoption, AdoptionApplication
from trees.models import Tree, Zipcode

from .models import Assignment, IssueTicket, MaintResult


class TicketApiTestBase(TestCase):
    def setUp(self):
        self.zip = Zipcode.objects.create(zipcode="10001", borough="Manhattan")
        Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        self.tree = Tree.objects.create(tree_id=1, zipcode=self.zip, address="1 A St", latitude=40.1, longitude=-73.1)
        self.tree2 = Tree.objects.create(tree_id=2, zipcode_id="11201", address="2 B St", latitude=40.2, longitude=-73.2)
        self.admin = User.objects.create_superuser("adm@t.io", "pw", name="管理")
        self.worker = User.objects.create_user("w@t.io", "pw", name="工", role="worker")
        WorkerArea.objects.create(user=Worker.objects.create(user=self.worker, employment_type="staff"), zipcode=self.zip)
        self.far_worker = User.objects.create_user("w2@t.io", "pw", name="遠", role="worker")
        WorkerArea.objects.create(
            user=Worker.objects.create(user=self.far_worker, employment_type="contracted"), zipcode_id="11201"
        )
        self.user = User.objects.create_user("u@t.io", "pw", name="民眾")
        self.other = User.objects.create_user("o@t.io", "pw", name="路人")
        self.adopter = User.objects.create_user("ad@t.io", "pw", name="認養人")
        app = AdoptionApplication.objects.create(user=self.adopter, tree=self.tree, status="approved")
        Adoption.objects.create(application=app)

    def client_for(self, user=None):
        client = APIClient()
        if user:
            client.force_authenticate(user)
        return client

    def post(self, user, url, data=None):
        return self.client_for(user).post(url, data or {}, format="json")

    def report(self, user, **extra):
        data = {"tree_id": self.tree.tree_id, "issue_type": "枝條斷裂", "description": "斷了", **extra}
        return self.post(user, "/api/tickets/", data)

    def accepted_ticket(self, tree=None):
        ticket_id = self.report(self.user, tree_id=(tree or self.tree).tree_id).json()["ticket_id"]
        self.assertEqual(self.post(self.admin, f"/api/tickets/{ticket_id}/review/", {"action": "accept"}).status_code, 200)
        return ticket_id

    def assign(self, ticket_id, assignee, days=3):
        due = (timezone.localdate() + timedelta(days=days)).isoformat()
        return self.post(self.admin, f"/api/tickets/{ticket_id}/assign/", {"assignee_id": assignee.pk, "due_date": due})

    def submit(self, user, assignment_id, **extra):
        data = {"work_date": timezone.localdate().isoformat(), "content": "已修剪", "note": "", "photo_urls": [], **extra}
        return self.post(user, f"/api/tickets/assignments/{assignment_id}/results/", data)


class ReportTests(TicketApiTestBase):
    def test_named_report_returns_ticket_shape(self):
        res = self.report(self.user, photo_urls=["/media/uploads/a.jpg", "/media/uploads/b.jpg", "/media/uploads/a.jpg"])
        self.assertEqual(res.status_code, 201, res.content)
        data = res.json()
        self.assertEqual(data["ticket_type"], "report")
        self.assertEqual(data["status"], "submitted")
        self.assertEqual(data["reporter_id"], self.user.pk)
        self.assertEqual(data["reporter_name"], "民眾")
        self.assertEqual(data["tree_address"], "1 A St")
        self.assertEqual(data["tree_borough"], "Manhattan")
        self.assertEqual(data["photos"], ["/media/uploads/a.jpg", "/media/uploads/b.jpg"])
        self.assertEqual(data["assignments"], [])

    def test_anonymous_report_stores_null_reporter_and_is_not_trackable(self):
        res = self.report(self.user, anonymous=True)
        self.assertEqual(res.status_code, 201)
        ticket = IssueTicket.objects.get(pk=res.json()["ticket_id"])
        self.assertIsNone(ticket.reporter_id)
        self.assertEqual(self.client_for(self.user).get("/api/tickets/?mine=true").json()["count"], 0)
        self.assertEqual(self.client_for(self.user).get(f"/api/tickets/{ticket.pk}/").status_code, 403)

    def test_guest_report_is_always_anonymous(self):
        guest = self.client_for()
        res = guest.post("/api/tickets/", {"tree_id": 1, "issue_type": "病蟲害", "anonymous": False}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        self.assertIsNone(res.json()["reporter_id"])
        self.assertIsNone(IssueTicket.objects.get(pk=res.json()["ticket_id"]).reporter_id)
        # 未登入仍不能查詢案件
        self.assertEqual(guest.get("/api/tickets/").status_code, 403)
        self.assertEqual(guest.get(f"/api/tickets/{res.json()['ticket_id']}/").status_code, 403)
        self.assertEqual(guest.post("/api/tickets/", {"tree_id": 999, "issue_type": "x"}, format="json").status_code, 400)

    def test_guest_can_browse_trees_without_seeing_reporters(self):
        self.report(self.user)
        guest = self.client_for()
        self.assertEqual(guest.get("/api/trees/").json()["count"], 2)
        self.assertEqual(guest.get("/api/trees/zipcodes/").status_code, 200)
        self.assertEqual(guest.get("/api/trees/species/").status_code, 200)
        detail = guest.get("/api/trees/1/").json()
        self.assertIsNone(detail["tickets"][0]["reporter_id"])
        self.assertIsNone(detail["tickets"][0]["reporter_name"])
        self.assertEqual(guest.get("/api/trees/?is_active=all").status_code, 403)
        self.assertEqual(guest.post("/api/trees/", {"tree_id": 9}, format="json").status_code, 403)
        self.assertEqual(guest.delete("/api/trees/1/").status_code, 403)

    def test_report_validation(self):
        self.assertEqual(self.report(self.user, tree_id=999).status_code, 400)
        self.assertEqual(self.report(self.user, issue_type="").status_code, 400)
        self.assertEqual(self.report(self.user, unknown=1).status_code, 400)
        Tree.objects.filter(pk=2).update(is_active=False)
        self.assertEqual(self.report(self.user, tree_id=2).status_code, 400)

    def test_non_admin_must_use_mine(self):
        self.report(self.user)
        self.assertEqual(self.client_for(self.user).get("/api/tickets/").status_code, 403)
        self.assertEqual(self.client_for(self.other).get("/api/tickets/?mine=true").json()["count"], 0)
        self.assertEqual(self.client_for(self.admin).get("/api/tickets/").json()["count"], 1)

    def test_detail_permissions_and_reporter_privacy(self):
        ticket_id = self.accepted_ticket()
        self.assertEqual(self.client_for(self.other).get(f"/api/tickets/{ticket_id}/").status_code, 403)
        self.assertEqual(self.client_for(self.user).get(f"/api/tickets/{ticket_id}/").status_code, 200)
        self.assign(ticket_id, self.worker)
        res = self.client_for(self.worker).get(f"/api/tickets/{ticket_id}/")
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.json()["reporter_id"])  # 處理人員看不到回報人身分
        self.assertEqual(self.client_for(self.admin).get(f"/api/tickets/{ticket_id}/").json()["reporter_id"], self.user.pk)
        self.assertEqual(self.client_for(self.admin).get("/api/tickets/999/").status_code, 404)


class AdminFlowTests(TicketApiTestBase):
    def test_review_once(self):
        ticket_id = self.report(self.user).json()["ticket_id"]
        self.assertEqual(self.post(self.user, f"/api/tickets/{ticket_id}/review/", {"action": "accept"}).status_code, 403)
        self.assertEqual(self.post(self.admin, f"/api/tickets/{ticket_id}/review/", {"action": "maybe"}).status_code, 400)
        res = self.post(self.admin, f"/api/tickets/{ticket_id}/review/", {"action": "reject"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.json()["status"], res.json()["accepted_by"]), ("rejected", self.admin.pk))
        self.assertEqual(self.post(self.admin, f"/api/tickets/{ticket_id}/review/", {"action": "accept"}).status_code, 400)
        # 不受理的案件不能分派
        self.assertEqual(self.assign(ticket_id, self.worker).status_code, 400)

    def test_assignable_lists_adopter_and_covering_workers(self):
        ticket_id = self.accepted_ticket()
        res = self.client_for(self.admin).get(f"/api/tickets/{ticket_id}/assignable/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["adopter"]["user_id"], self.adopter.pk)
        self.assertEqual([w["user_id"] for w in res.json()["workers"]], [self.worker.pk])
        self.assertEqual(res.json()["workers"][0]["zipcodes"], ["10001"])

    def test_assignee_must_cover_area_or_be_adopter(self):
        ticket_id = self.accepted_ticket()
        self.assertEqual(self.assign(ticket_id, self.far_worker).status_code, 400)
        self.assertEqual(self.assign(ticket_id, self.other).status_code, 400)
        self.assertEqual(self.assign(ticket_id, self.adopter).status_code, 200)
        self.assertEqual(self.assign(ticket_id, self.worker, days=-1).status_code, 400)
        res = self.assign(ticket_id, self.worker)
        self.assertEqual(res.status_code, 200)
        # 多次分派，最新在前
        self.assertEqual([a["assignee_id"] for a in res.json()["assignments"]], [self.worker.pk, self.adopter.pk])

    def test_full_flow_with_need_more_and_resolve(self):
        ticket_id = self.accepted_ticket()
        res = self.assign(ticket_id, self.worker)
        assignment_id = res.json()["assignments"][0]["assignment_id"]

        tasks = self.client_for(self.worker).get("/api/tickets/assignments/mine/").json()
        self.assertEqual([t["assignment_id"] for t in tasks], [assignment_id])
        self.assertEqual((tasks[0]["latest_status"], tasks[0]["resolved"]), (None, False))

        # 只有本人可以回報；結案前沒有通過的結果不能結案
        self.assertEqual(self.submit(self.other, assignment_id).status_code, 403)
        self.assertEqual(self.post(self.admin, f"/api/tickets/{ticket_id}/resolve/").status_code, 400)
        future = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertEqual(self.submit(self.worker, assignment_id, work_date=future).status_code, 400)

        res = self.submit(self.worker, assignment_id, photo_urls=["/media/uploads/r.jpg"])
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["latest_status"], "pending")
        self.assertEqual(res.json()["results"][0]["photos"], ["/media/uploads/r.jpg"])
        self.assertEqual(self.submit(self.worker, assignment_id).status_code, 400)  # 已有待檢查的結果

        results = self.client_for(self.admin).get("/api/tickets/results/?status=pending").json()
        self.assertEqual(results["count"], 1)
        result_id = results["results"][0]["result_id"]
        self.assertEqual(results["results"][0]["assignee_name"], "工")
        url = f"/api/tickets/results/{result_id}/review/"
        self.assertEqual(self.post(self.admin, url, {"status": "need_more", "review_comment": ""}).status_code, 400)
        res = self.post(self.admin, url, {"status": "need_more", "review_comment": "請補照片"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.json()["status"], res.json()["reviewed_by"]), ("need_more", self.admin.pk))
        self.assertEqual(self.post(self.admin, url, {"status": "approved"}).status_code, 400)  # 已檢查過

        # need_more 會回到待辦清單；補件後通過
        tasks = self.client_for(self.worker).get("/api/tickets/assignments/mine/").json()
        self.assertEqual(tasks[0]["latest_status"], "need_more")
        self.assertEqual(self.submit(self.worker, assignment_id, content="補上照片").status_code, 201)
        second = MaintResult.objects.filter(assignment_id=assignment_id).latest("result_id")
        self.post(self.admin, f"/api/tickets/results/{second.pk}/review/", {"status": "approved"})
        self.assertEqual(self.client_for(self.worker).get("/api/tickets/assignments/mine/").json(), [])
        done = self.client_for(self.worker).get("/api/tickets/assignments/mine/?done=true").json()
        self.assertEqual(done[0]["latest_status"], "approved")

        res = self.post(self.admin, f"/api/tickets/{ticket_id}/resolve/")
        self.assertEqual(res.status_code, 200)
        self.assertIsNotNone(res.json()["resolved_at"])
        self.assertEqual(self.post(self.admin, f"/api/tickets/{ticket_id}/resolve/").status_code, 400)

        # 回報人可以看到處理結果
        mine = self.client_for(self.user).get("/api/tickets/?mine=true").json()["results"][0]
        self.assertEqual(mine["assignments"][0]["results"][0]["status"], "approved")

    def test_reassigned_assignment_cannot_submit(self):
        ticket_id = self.accepted_ticket()
        first = self.assign(ticket_id, self.adopter).json()["assignments"][0]["assignment_id"]
        self.assign(ticket_id, self.worker)
        self.assertEqual(self.submit(self.adopter, first).status_code, 400)
        done = self.client_for(self.adopter).get("/api/tickets/assignments/mine/?done=true").json()
        self.assertTrue(done[0]["superseded"])

    def test_scheduled_ticket(self):
        url = "/api/tickets/scheduled/"
        self.assertEqual(self.post(self.worker, url, {"tree_id": 2, "issue_type": "定期修剪"}).status_code, 403)
        # 有認養人的樹不建立定期維護
        self.assertEqual(self.post(self.admin, url, {"tree_id": 1, "issue_type": "定期修剪"}).status_code, 400)
        res = self.post(self.admin, url, {"tree_id": 2, "issue_type": "定期修剪", "description": "每季"})
        self.assertEqual(res.status_code, 201, res.content)
        data = res.json()
        self.assertEqual((data["ticket_type"], data["status"], data["reporter_id"]), ("scheduled", "accepted", None))
        self.assertEqual(data["accepted_by"], self.admin.pk)

    def test_stage_and_search_filters(self):
        pending = self.report(self.user).json()["ticket_id"]
        unassigned = self.accepted_ticket()
        in_progress = self.accepted_ticket()
        self.assign(in_progress, self.worker)
        admin = self.client_for(self.admin)

        def ids(query):
            return [t["ticket_id"] for t in admin.get(f"/api/tickets/?{query}").json()["results"]]

        self.assertEqual(ids("stage=pending"), [pending])
        self.assertEqual(ids("stage=unassigned"), [unassigned])
        self.assertEqual(ids("stage=in_progress"), [in_progress])
        self.assertEqual(ids("stage=resolved"), [])
        self.assertEqual(admin.get("/api/tickets/?stage=bogus").status_code, 400)
        self.assertEqual(len(ids("search=枝條")), 3)
        self.assertEqual(ids(f"search={pending}&status=submitted"), [pending])
        self.assertEqual(ids("tree_id=2"), [])

    def test_open_assignments_count_on_workers(self):
        ticket_id = self.accepted_ticket()
        self.assign(ticket_id, self.worker)
        workers = self.client_for(self.admin).get("/api/accounts/workers/?zipcode=10001").json()
        self.assertEqual([(w["user_id"], w["open_assignments"]) for w in workers], [(self.worker.pk, 1)])
        assignment = Assignment.objects.get(ticket_id=ticket_id)
        self.submit(self.worker, assignment.pk)
        workers = self.client_for(self.admin).get("/api/accounts/workers/?zipcode=10001").json()
        self.assertEqual(workers[0]["open_assignments"], 0)


class TicketCancelTests(TicketApiTestBase):
    """取消案件：回報人或管理員在結案前任何階段都能取消，並留下取消紀錄。"""

    def cancel(self, user, ticket_id, reason="誤報，已自行處理"):
        return self.post(user, f"/api/tickets/{ticket_id}/cancel/", {"reason": reason})

    def test_reporter_cancels_submitted_report(self):
        ticket_id = self.report(self.user).json()["ticket_id"]
        self.assertTrue(self.client_for(self.user).get(f"/api/tickets/{ticket_id}/").json()["can_cancel"])
        res = self.cancel(self.user, ticket_id)
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertEqual(body["status"], "cancelled")
        self.assertEqual(body["cancelled_by_name"], "民眾")
        self.assertEqual(body["cancel_reason"], "誤報，已自行處理")
        self.assertIsNotNone(body["cancelled_at"])
        self.assertFalse(body["can_cancel"])
        # 已取消的案件不能再取消，也不能再審核
        self.assertEqual(self.cancel(self.user, ticket_id).status_code, 400)
        self.assertEqual(self.post(self.admin, f"/api/tickets/{ticket_id}/review/", {"action": "accept"}).status_code, 400)

    def test_reason_required(self):
        ticket_id = self.report(self.user).json()["ticket_id"]
        res = self.cancel(self.user, ticket_id, reason="  ")
        self.assertEqual(res.status_code, 400)
        self.assertIn("reason", res.json())

    def test_other_user_cannot_cancel(self):
        ticket_id = self.report(self.user).json()["ticket_id"]
        self.assertEqual(self.cancel(self.other, ticket_id).status_code, 403)
        self.assertEqual(self.cancel(self.worker, ticket_id).status_code, 403)

    def test_cancel_in_progress_removes_task_and_pending_review(self):
        ticket_id = self.accepted_ticket()
        assignment_id = self.assign(ticket_id, self.worker).json()["assignments"][0]["assignment_id"]
        self.assertEqual(self.submit(self.worker, assignment_id).status_code, 201)
        self.assertEqual(len(self.client_for(self.admin).get("/api/tickets/results/?status=pending").json()["results"]), 1)

        res = self.cancel(self.user, ticket_id, reason="樹已被颱風吹倒，另案處理")
        self.assertEqual(res.status_code, 200, res.content)
        # 處理人員的待辦消失、已完成清單標示已取消；管理員不需再檢查結果
        self.assertEqual(self.client_for(self.worker).get("/api/tickets/assignments/mine/").json(), [])
        done = self.client_for(self.worker).get("/api/tickets/assignments/mine/?done=true").json()
        self.assertTrue(done[0]["cancelled"])
        self.assertEqual(self.client_for(self.admin).get("/api/tickets/results/?status=pending").json()["results"], [])
        result_id = MaintResult.objects.get().result_id
        res = self.post(self.admin, f"/api/tickets/results/{result_id}/review/", {"status": "approved"})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.post(self.admin, f"/api/tickets/{ticket_id}/resolve/").status_code, 400)
        # 分派與結果保留作為歷史
        self.assertEqual(Assignment.objects.count(), 1)

    def test_admin_cancels_scheduled_and_anonymous(self):
        scheduled = self.post(self.admin, "/api/tickets/scheduled/", {"tree_id": self.tree2.tree_id}).json()["ticket_id"]
        anonymous = self.report(None).json()["ticket_id"]
        for ticket_id in (scheduled, anonymous):
            res = self.cancel(self.admin, ticket_id, reason="重複建立")
            self.assertEqual(res.status_code, 200, res.content)
            self.assertEqual(res.json()["cancelled_by_name"], "管理")

    def test_cannot_cancel_closed(self):
        rejected = self.report(self.user).json()["ticket_id"]
        self.post(self.admin, f"/api/tickets/{rejected}/review/", {"action": "reject"})
        self.assertEqual(self.cancel(self.admin, rejected).status_code, 400)
        resolved = self.accepted_ticket()
        IssueTicket.objects.filter(pk=resolved).update(resolved_at=timezone.now())
        self.assertEqual(self.cancel(self.admin, resolved).status_code, 400)
        self.assertEqual(self.cancel(self.user, resolved).status_code, 400)

    def test_stage_filter_and_open_ticket_count(self):
        ticket_id = self.report(self.user).json()["ticket_id"]
        self.assertEqual(self.client_for().get("/api/trees/1/").json()["open_ticket_count"], 1)
        self.cancel(self.user, ticket_id)
        self.assertEqual(self.client_for().get("/api/trees/1/").json()["open_ticket_count"], 0)
        rows = self.client_for(self.admin).get("/api/tickets/?stage=cancelled").json()["results"]
        self.assertEqual([r["ticket_id"] for r in rows], [ticket_id])

    def test_reporter_identity_hidden_from_others(self):
        ticket_id = self.report(self.user).json()["ticket_id"]
        self.cancel(self.user, ticket_id)
        # 路樹詳情是公開的：回報人自行取消時不揭露取消者
        ticket = self.client_for(self.other).get("/api/trees/1/").json()["tickets"][0]
        self.assertIsNone(ticket["cancelled_by_name"])
        self.assertEqual(ticket["cancel_reason"], "誤報，已自行處理")

    def test_database_constraint(self):
        from django.db import IntegrityError, transaction

        ticket_id = self.report(self.user).json()["ticket_id"]
        with self.assertRaises(IntegrityError), transaction.atomic():
            IssueTicket.objects.filter(pk=ticket_id).update(status="cancelled")
