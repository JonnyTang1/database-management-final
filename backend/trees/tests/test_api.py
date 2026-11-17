from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from trees.models import MaintenanceTask, Tree

from .helpers import make_tree, make_user


class TreeApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user()
        self.client.force_authenticate(self.user)

    def test_requires_login(self):
        self.assertEqual(APIClient().get("/api/trees/trees/").status_code, 403)

    def test_list_and_filter(self):
        make_tree("T00001", health=Tree.Health.DANGER)
        make_tree("T00002")
        res = self.client.get("/api/trees/trees/", {"health": "danger"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual([t["code"] for t in res.json()["results"]], ["T00001"])

    def test_reference_data_is_staff_only_for_writes(self):
        self.assertEqual(self.client.get("/api/trees/species/").status_code, 200)
        self.assertEqual(self.client.post("/api/trees/species/", {"common_name": "楓香"}).status_code, 403)
        self.client.force_authenticate(make_user("admin", staff=True))
        self.assertEqual(self.client.post("/api/trees/species/", {"common_name": "楓香"}).status_code, 201)

    def test_delete_tree_requires_staff(self):
        tree = make_tree()
        self.assertEqual(self.client.delete(f"/api/trees/trees/{tree.id}/").status_code, 403)

    def test_inspection_updates_tree_health_and_records_inspector(self):
        tree = make_tree()
        today = timezone.localdate()
        res = self.client.post(
            "/api/trees/inspections/",
            {"tree": tree.id, "inspected_on": today.isoformat(), "health": "attention"},
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["inspector_name"], "user")
        tree.refresh_from_db()
        self.assertEqual(tree.health, "attention")

        # 補登較舊的巡查不會覆寫目前狀態
        self.client.post(
            "/api/trees/inspections/",
            {"tree": tree.id, "inspected_on": (today - timedelta(days=30)).isoformat(), "health": "normal"},
        )
        tree.refresh_from_db()
        self.assertEqual(tree.health, "attention")

    def test_inspection_date_cannot_be_in_future(self):
        tree = make_tree()
        future = timezone.localdate() + timedelta(days=1)
        res = self.client.post(
            "/api/trees/inspections/", {"tree": tree.id, "inspected_on": future.isoformat(), "health": "normal"}
        )
        self.assertEqual(res.status_code, 400)

    def test_completing_task_sets_date_and_removal_marks_tree(self):
        tree = make_tree()
        task = MaintenanceTask.objects.create(tree=tree, kind=MaintenanceTask.Kind.REMOVAL)
        res = self.client.patch(f"/api/trees/tasks/{task.id}/", {"status": "done"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["completed_on"], timezone.localdate().isoformat())
        tree.refresh_from_db()
        self.assertEqual(tree.status, Tree.Status.REMOVED)

    def test_dashboard(self):
        make_tree("T00001", health=Tree.Health.DANGER)
        res = self.client.get("/api/trees/dashboard/")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["tree_total"], 1)
        self.assertEqual(next(h for h in data["health"] if h["value"] == "danger")["count"], 1)


class SeedDemoTests(TestCase):
    def test_seed_demo(self):
        call_command("seed_demo", trees=5, stdout=open("/dev/null", "w"))
        self.assertEqual(Tree.objects.count(), 5)
