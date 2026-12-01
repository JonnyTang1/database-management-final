"""認養相關 API 的測試：申請 → 核准 → 日誌 → 違規 → 停權。

執行：docker compose exec web python manage.py test adoptions wishes
（或 cd backend && DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py test adoptions wishes）
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from adoptions.models import Adoption, AdoptionApplication, CareLog, LogPhoto, Suspension
from tickets.models import IssueTicket
from trees.models import Tree, Zipcode

User = get_user_model()


class AdoptionApiTestBase(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin@example.com", "pw", name="管理員")
        self.alice = User.objects.create_user("alice@example.com", "pw", name="Alice")
        self.bob = User.objects.create_user("bob@example.com", "pw", name="Bob")
        self.worker = User.objects.create_user("w@example.com", "pw", name="Worker", role="worker")
        self.zipcode = Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        self.tree = self.make_tree(1)
        self.tree2 = self.make_tree(2)

    def make_tree(self, tree_id, **kwargs):
        return Tree.objects.create(
            tree_id=tree_id, zipcode=self.zipcode, address=f"{tree_id} Main St",
            latitude=40 + tree_id / 1000, longitude=-73.9, **kwargs,
        )

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def apply(self, user, tree):
        return self.client_for(user).post("/api/adoptions/applications/", {"tree_id": tree.tree_id}, format="json")

    def approve(self, application_id, status="approved"):
        return self.client_for(self.admin).post(
            f"/api/adoptions/applications/{application_id}/review/", {"status": status}, format="json"
        )

    def adopt(self, user, tree):
        res = self.apply(user, tree)
        self.assertEqual(res.status_code, 201, res.content)
        app_id = res.json()["application_id"]
        self.assertEqual(self.approve(app_id).status_code, 200)
        return app_id


class ApplicationTests(AdoptionApiTestBase):
    def test_apply_and_approve_creates_adoption_and_closes_tree(self):
        res = self.apply(self.alice, self.tree)
        self.assertEqual(res.status_code, 201)
        body = res.json()
        self.assertEqual(body["status"], "submitted")
        self.assertEqual(body["tree_address"], "1 Main St")
        self.assertEqual(body["applicant_current_adoptions"], 0)

        res = self.approve(body["application_id"])
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["reviewed_by_name"], "管理員")
        self.assertTrue(Adoption.objects.filter(pk=body["application_id"], released_at__isnull=True).exists())
        self.tree.refresh_from_db()
        self.assertFalse(self.tree.adoption_open)

    def test_approving_one_rejects_other_pending_applications_for_same_tree(self):
        a = self.apply(self.alice, self.tree).json()["application_id"]
        b = self.apply(self.bob, self.tree).json()["application_id"]
        self.approve(a)
        other = AdoptionApplication.objects.get(pk=b)
        self.assertEqual(other.status, "rejected")
        self.assertIsNotNone(other.review_note)
        self.assertEqual(self.approve(b).status_code, 400)

    def test_cannot_apply_twice_or_for_closed_inactive_or_adopted_tree(self):
        self.assertEqual(self.apply(self.alice, self.tree).status_code, 201)
        self.assertEqual(self.apply(self.alice, self.tree).status_code, 400)  # 重複申請

        Tree.objects.filter(pk=2).update(adoption_open=False)
        self.assertEqual(self.apply(self.bob, self.tree2).status_code, 400)
        Tree.objects.filter(pk=2).update(adoption_open=True, is_active=False)
        self.assertEqual(self.apply(self.bob, self.tree2).status_code, 400)
        res = self.client_for(self.bob).post("/api/adoptions/applications/", {"tree_id": 999}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_only_general_users_can_apply(self):
        self.assertEqual(self.apply(self.worker, self.tree).status_code, 403)
        self.assertEqual(self.apply(self.admin, self.tree).status_code, 403)

    def test_review_twice_and_non_admin_review_are_refused(self):
        app_id = self.apply(self.alice, self.tree).json()["application_id"]
        res = self.client_for(self.alice).post(
            f"/api/adoptions/applications/{app_id}/review/", {"status": "approved"}, format="json"
        )
        self.assertEqual(res.status_code, 403)
        self.assertEqual(self.approve(app_id, "rejected").status_code, 200)
        self.assertEqual(self.approve(app_id).status_code, 400)
        self.assertEqual(self.approve(9999).status_code, 404)

    def test_invalid_review_status_and_extra_fields(self):
        app_id = self.apply(self.alice, self.tree).json()["application_id"]
        admin = self.client_for(self.admin)
        url = f"/api/adoptions/applications/{app_id}/review/"
        self.assertEqual(admin.post(url, {"status": "maybe"}, format="json").status_code, 400)
        self.assertEqual(admin.post(url, {"status": "approved", "user_id": 1}, format="json").status_code, 400)

    def test_list_visibility_and_applicant_stats(self):
        self.adopt(self.alice, self.tree)
        self.apply(self.alice, self.tree2)
        self.apply(self.bob, self.tree2)

        res = self.client_for(self.alice).get("/api/adoptions/applications/?mine=true")
        self.assertEqual(res.json()["count"], 2)
        self.assertEqual(self.client_for(self.alice).get("/api/adoptions/applications/").status_code, 403)

        res = self.client_for(self.admin).get("/api/adoptions/applications/?status=submitted")
        rows = {r["user_name"]: r for r in res.json()["results"]}
        self.assertEqual(set(rows), {"Alice", "Bob"})
        self.assertEqual(rows["Alice"]["applicant_current_adoptions"], 1)
        self.assertEqual(rows["Bob"]["applicant_current_adoptions"], 0)
        self.assertFalse(rows["Alice"]["applicant_suspended"])


class AdoptionAndCareLogTests(AdoptionApiTestBase):
    def setUp(self):
        super().setUp()
        self.app_id = self.adopt(self.alice, self.tree)
        self.today = timezone.localdate().isoformat()

    def submit_log(self, user=None, **overrides):
        body = {"application_id": self.app_id, "work_date": self.today, "content": "澆水", "note": "",
                "photo_urls": ["/media/a.jpg", "/media/a.jpg", "/media/b.jpg"]}
        body.update(overrides)
        return self.client_for(user or self.alice).post("/api/adoptions/care-logs/", body, format="json")

    def review_log(self, log_id, status="approved", points=10):
        return self.client_for(self.admin).post(
            f"/api/adoptions/care-logs/{log_id}/review/", {"status": status, "points_earned": points}, format="json"
        )

    def test_submit_log_dedupes_photos(self):
        res = self.submit_log()
        self.assertEqual(res.status_code, 201, res.content)
        body = res.json()
        self.assertEqual(body["photos"], ["/media/a.jpg", "/media/b.jpg"])
        self.assertIsNone(body["note"])
        self.assertEqual(LogPhoto.objects.filter(log_id=body["log_id"]).count(), 2)

    def test_log_rules(self):
        self.assertEqual(self.submit_log(user=self.bob).status_code, 403)  # 不是認養人
        future = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertEqual(self.submit_log(work_date=future).status_code, 400)
        past = (timezone.localdate() - timedelta(days=30)).isoformat()
        self.assertEqual(self.submit_log(work_date=past).status_code, 400)  # 早於認養開始
        self.assertEqual(self.submit_log(content="  ").status_code, 400)
        self.assertEqual(self.submit_log(application_id=999).status_code, 400)

    def test_review_points_and_adoption_summary(self):
        log1 = self.submit_log().json()["log_id"]
        log2 = self.submit_log().json()["log_id"]
        self.assertEqual(self.review_log(log1, points=10).json()["points_earned"], 10)
        # 駁回時積分強制為 0
        self.assertEqual(self.review_log(log2, status="rejected", points=99).json()["points_earned"], 0)
        self.assertEqual(self.review_log(log1).status_code, 400)  # 已審核
        self.assertEqual(self.review_log(log1, points=-1).status_code, 400)

        self.client_for(self.admin).post("/api/adoptions/violations/", {
            "application_id": self.app_id, "reason": "未提交日誌", "points_deducted": 3,
        }, format="json")

        mine = self.client_for(self.alice).get("/api/adoptions/mine/").json()
        self.assertEqual(len(mine), 1)
        summary = mine[0]
        self.assertEqual(summary["points_earned"], 10)
        self.assertEqual(summary["points_deducted"], 3)
        self.assertEqual(summary["net_points"], 7)
        self.assertEqual(summary["log_count"], 2)
        self.assertEqual(summary["violation_count"], 1)
        self.assertEqual(summary["last_log_date"], self.today)

    def test_care_log_list_filters(self):
        self.submit_log()
        alice = self.client_for(self.alice)
        self.assertEqual(alice.get("/api/adoptions/care-logs/?mine=true").json()["count"], 1)
        self.assertEqual(alice.get("/api/adoptions/care-logs/").status_code, 403)
        admin = self.client_for(self.admin)
        self.assertEqual(admin.get("/api/adoptions/care-logs/?status=approved").json()["count"], 0)
        self.assertEqual(admin.get("/api/adoptions/care-logs/?status=bogus").status_code, 400)

    def test_release_reopens_tree_and_blocks_new_logs(self):
        self.assertEqual(self.client_for(self.bob).post(f"/api/adoptions/{self.app_id}/release/").status_code, 403)
        res = self.client_for(self.alice).post(f"/api/adoptions/{self.app_id}/release/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["end_reason"], "voluntary")
        self.tree.refresh_from_db()
        self.assertTrue(self.tree.adoption_open)
        self.assertEqual(self.submit_log().status_code, 400)
        self.assertEqual(self.client_for(self.alice).post(f"/api/adoptions/{self.app_id}/release/").status_code, 400)
        # 樹重新開放後，其他人可以申請
        self.assertEqual(self.apply(self.bob, self.tree).status_code, 201)

    def test_admin_adoption_list_and_detail(self):
        admin = self.client_for(self.admin)
        self.assertEqual(len(admin.get(f"/api/adoptions/?user_id={self.alice.pk}&current=true").json()), 1)
        self.assertEqual(len(admin.get(f"/api/adoptions/?user_id={self.bob.pk}").json()), 0)
        self.assertEqual(self.client_for(self.alice).get("/api/adoptions/").status_code, 403)
        self.assertEqual(self.client_for(self.alice).get(f"/api/adoptions/{self.app_id}/").status_code, 200)
        self.assertEqual(self.client_for(self.bob).get(f"/api/adoptions/{self.app_id}/").status_code, 403)


class ViolationAndSuspensionTests(AdoptionApiTestBase):
    def setUp(self):
        super().setUp()
        self.app1 = self.adopt(self.alice, self.tree)
        self.app2 = self.adopt(self.alice, self.tree2)

    def violate(self, **body):
        data = {"application_id": self.app1, "reason": "疏於維護", "points_deducted": 5}
        data.update(body)
        return self.client_for(self.admin).post("/api/adoptions/violations/", data, format="json")

    def suspend(self, **body):
        data = {"user_id": self.alice.pk, "reason": "違規過多", "application_ids": []}
        data.update(body)
        return self.client_for(self.admin).post("/api/adoptions/suspensions/", data, format="json")

    def test_violation_rules(self):
        self.assertEqual(self.violate(points_deducted=0).status_code, 400)
        self.assertEqual(self.violate(reason="").status_code, 400)
        self.assertEqual(self.violate(application_id=999).status_code, 400)
        other_ticket = IssueTicket.objects.create(tree=self.tree2, issue_type="枝條斷裂")
        self.assertEqual(self.violate(ticket_id=other_ticket.pk).status_code, 400)  # 案件不屬於這棵樹
        ticket = IssueTicket.objects.create(tree=self.tree, issue_type="枝條斷裂")
        res = self.violate(ticket_id=ticket.pk)
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["recorded_by_name"], "管理員")

        res = self.client_for(self.alice).post("/api/adoptions/violations/", {
            "application_id": self.app1, "reason": "x", "points_deducted": 1}, format="json")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(len(self.client_for(self.alice).get("/api/adoptions/violations/?mine=true").json()), 1)
        self.assertEqual(len(self.client_for(self.bob).get("/api/adoptions/violations/?mine=true").json()), 0)

    def test_adopter_summary_orders_by_violations(self):
        self.adopt(self.bob, self.make_tree(3))
        self.violate()
        self.violate()
        rows = self.client_for(self.admin).get("/api/adoptions/adopters/").json()
        self.assertEqual([r["user_name"] for r in rows], ["Alice", "Bob"])
        self.assertEqual(rows[0]["violation_count"], 2)
        self.assertEqual(rows[0]["points_deducted"], 10)
        self.assertEqual(rows[0]["total_points"], -10)
        self.assertEqual(rows[0]["current_adoptions"], 2)
        self.assertIsNotNone(rows[0]["last_violation_at"])

    def test_partial_suspension(self):
        res = self.suspend(application_ids=[self.app1])
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["terminated_applications"], [self.app1])
        a1, a2 = Adoption.objects.get(pk=self.app1), Adoption.objects.get(pk=self.app2)
        self.assertEqual(a1.end_reason, "suspended")
        self.assertEqual(a1.suspension_id, res.json()["suspension_id"])
        self.assertIsNone(a2.released_at)
        self.tree.refresh_from_db()
        self.assertTrue(self.tree.adoption_open)

    def test_full_suspension_blocks_future_applications(self):
        pending = self.apply(self.alice, self.make_tree(3)).json()["application_id"]
        res = self.suspend()
        self.assertEqual(sorted(res.json()["terminated_applications"]), sorted([self.app1, self.app2]))
        self.assertEqual(AdoptionApplication.objects.get(pk=pending).status, "rejected")
        self.assertEqual(self.apply(self.alice, self.tree).status_code, 400)
        self.assertEqual(self.suspend().status_code, 400)  # 已無進行中的認養
        listed = self.client_for(self.admin).get("/api/adoptions/suspensions/").json()
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["user_name"], "Alice")

    def test_suspension_rejects_unknown_application_ids(self):
        self.assertEqual(self.suspend(application_ids=[999]).status_code, 400)
        self.assertEqual(self.suspend(user_id=999).status_code, 400)
        self.assertFalse(Suspension.objects.exists())

    def test_non_admin_cannot_suspend(self):
        res = self.client_for(self.bob).post("/api/adoptions/suspensions/", {
            "user_id": self.alice.pk, "reason": "x"}, format="json")
        self.assertEqual(res.status_code, 403)


class SuspensionLiftTests(AdoptionApiTestBase):
    """復權：恢復申請資格，但停權紀錄與已終止的認養保留。"""

    def setUp(self):
        super().setUp()
        self.app1 = self.adopt(self.alice, self.tree)
        res = self.client_for(self.admin).post(
            "/api/adoptions/suspensions/", {"user_id": self.alice.pk, "reason": "違規過多"}, format="json"
        )
        self.suspension_id = res.json()["suspension_id"]

    def lift(self, user=None, reason="已完成照護課程，改善情形良好", suspension_id=None):
        return self.client_for(user or self.admin).post(
            f"/api/adoptions/suspensions/{suspension_id or self.suspension_id}/lift/", {"reason": reason}, format="json"
        )

    def test_lift_restores_application_but_keeps_history(self):
        self.assertEqual(self.apply(self.alice, self.tree2).status_code, 400)
        res = self.lift()
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertFalse(body["is_active"])
        self.assertEqual(body["lifted_by_name"], "管理員")
        self.assertEqual(body["lift_reason"], "已完成照護課程，改善情形良好")
        self.assertEqual(body["terminated_applications"], [self.app1])

        # 可再申請、也能被核准
        app_id = self.adopt(self.alice, self.tree2)
        self.assertTrue(Adoption.objects.filter(pk=app_id, released_at__isnull=True).exists())
        # 停權時終止的認養不會恢復
        self.assertEqual(Adoption.objects.get(pk=self.app1).end_reason, "suspended")
        # 管理員仍看得到歷來的停權次數，但已不是停權中
        summary = {r["user_name"]: r for r in self.client_for(self.admin).get("/api/adoptions/adopters/").json()}
        self.assertFalse(summary["Alice"]["suspended"])
        self.assertEqual(summary["Alice"]["suspension_count"], 1)

    def test_application_review_shows_history(self):
        self.lift()
        app_id = self.apply(self.alice, self.tree2).json()["application_id"]
        rows = self.client_for(self.admin).get("/api/adoptions/applications/?status=submitted").json()["results"]
        row = next(r for r in rows if r["application_id"] == app_id)
        self.assertFalse(row["applicant_suspended"])
        self.assertEqual(row["applicant_suspension_count"], 1)

    def test_cannot_lift_twice_and_reason_required(self):
        self.assertEqual(self.lift(reason=" ").status_code, 400)
        self.assertEqual(self.lift().status_code, 200)
        self.assertEqual(self.lift().status_code, 400)
        self.assertEqual(self.lift(suspension_id=999).status_code, 404)

    def test_only_admin(self):
        self.assertEqual(self.lift(user=self.alice).status_code, 403)
        self.assertTrue(Suspension.objects.get(pk=self.suspension_id).is_active)

    def test_can_be_suspended_again_after_lift(self):
        self.lift()
        self.adopt(self.alice, self.tree2)
        res = self.client_for(self.admin).post(
            "/api/adoptions/suspensions/", {"user_id": self.alice.pk, "reason": "再次違規"}, format="json"
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(self.apply(self.alice, self.make_tree(3)).status_code, 400)
        active = self.client_for(self.admin).get("/api/adoptions/suspensions/?active=true").json()
        self.assertEqual([s["reason"] for s in active], ["再次違規"])
        self.assertEqual(len(self.client_for(self.admin).get("/api/adoptions/suspensions/").json()), 2)

    def test_database_constraint(self):
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError), transaction.atomic():
            Suspension.objects.filter(pk=self.suspension_id).update(lifted_at=timezone.now())

    def test_my_suspensions(self):
        rows = self.client_for(self.alice).get("/api/adoptions/suspensions/mine/").json()
        self.assertEqual([(r["suspension_id"], r["is_active"]) for r in rows], [(self.suspension_id, True)])
        self.assertEqual(rows[0]["reason"], "違規過多")
        self.lift()
        rows = self.client_for(self.alice).get("/api/adoptions/suspensions/mine/").json()
        self.assertFalse(rows[0]["is_active"])
        # 只看得到自己的紀錄；一般使用者不能看全部
        self.assertEqual(self.client_for(self.bob).get("/api/adoptions/suspensions/mine/").json(), [])
        self.assertEqual(self.client_for(self.bob).get("/api/adoptions/suspensions/").status_code, 403)


class TreeRemovalTests(AdoptionApiTestBase):
    def test_end_adoptions_for_removed_tree(self):
        from adoptions.services import end_adoptions_for_removed_tree

        app_id = self.adopt(self.alice, self.tree)
        pending = AdoptionApplication.objects.create(user=self.bob, tree=self.tree).pk
        end_adoptions_for_removed_tree(self.tree)
        adoption = Adoption.objects.get(pk=app_id)
        self.assertEqual(adoption.end_reason, "tree_removed")
        self.assertIsNotNone(adoption.released_at)
        self.assertEqual(AdoptionApplication.objects.get(pk=pending).status, "rejected")
        self.assertEqual(CareLog.objects.count(), 0)
