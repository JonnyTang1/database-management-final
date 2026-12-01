"""種樹許願 API 的測試：提出 → 審核 → 依服務範圍指定人員 → 種植。"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Worker, WorkerArea
from trees.models import SpeciesTrait, Tree, Zipcode
from wishes.models import WishRequest

User = get_user_model()


class WishApiTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin@example.com", "pw", name="管理員")
        self.alice = User.objects.create_user("alice@example.com", "pw", name="Alice")
        self.bob = User.objects.create_user("bob@example.com", "pw", name="Bob")
        self.brooklyn = Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        self.manhattan = Zipcode.objects.create(zipcode="10001", borough="Manhattan")
        self.maple = SpeciesTrait.objects.create(spc_common="red maple", near_wire_ok=True)
        # 已有路樹讓許願地點能推定郵遞區號
        Tree.objects.create(tree_id=1, zipcode=self.brooklyn, address="1 Court St", latitude=40.690000, longitude=-73.990000)
        Tree.objects.create(tree_id=2, zipcode=self.manhattan, address="1 5th Ave", latitude=40.750000, longitude=-73.990000)

        self.w_brooklyn = self.make_worker("wb@example.com", "Brooklyn Worker", [self.brooklyn])
        self.w_manhattan = self.make_worker("wm@example.com", "Manhattan Worker", [self.manhattan])

    def make_worker(self, email, name, zipcodes):
        user = User.objects.create_user(email, "pw", name=name, role="worker")
        worker = Worker.objects.create(user=user, employment_type="staff")
        WorkerArea.objects.bulk_create([WorkerArea(user=worker, zipcode=z) for z in zipcodes])
        return user

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def create_wish(self, user=None, **overrides):
        body = {"wished_species": "red maple", "address": "Near 1 Court St", "lat": 40.6912345678, "lng": -73.9898765}
        body.update(overrides)
        return self.client_for(user or self.alice).post("/api/wishes/", body, format="json")

    def admin_post(self, url, body):
        return self.client_for(self.admin).post(url, body, format="json")

    def approved_wish(self):
        wish_id = self.create_wish().json()["wish_id"]
        self.assertEqual(self.admin_post(f"/api/wishes/{wish_id}/review/", {"status": "approved"}).status_code, 200)
        return wish_id

    def test_create_wish_rounds_coordinates_and_derives_zipcode(self):
        res = self.create_wish()
        self.assertEqual(res.status_code, 201, res.content)
        body = res.json()
        self.assertEqual(body["status"], "submitted")
        self.assertEqual(body["requester_name"], "Alice")
        self.assertEqual(body["lat"], 40.691235)
        self.assertEqual(body["zipcode"], "11201")

    def test_create_wish_validation(self):
        self.assertEqual(self.create_wish(wished_species="unknown").status_code, 400)
        self.assertEqual(self.create_wish(address="  ").status_code, 400)
        self.assertEqual(self.create_wish(lat=91).status_code, 400)
        self.assertEqual(self.create_wish(requester_id=99).status_code, 400)  # 不允許指定提出人

    def test_list_visibility(self):
        self.create_wish()
        self.create_wish(user=self.bob)
        self.assertEqual(self.client_for(self.alice).get("/api/wishes/?mine=true").json()["count"], 1)
        self.assertEqual(self.client_for(self.alice).get("/api/wishes/").status_code, 403)
        self.assertEqual(self.client_for(self.admin).get("/api/wishes/?status=submitted").json()["count"], 2)

    def test_review_rules(self):
        wish_id = self.create_wish().json()["wish_id"]
        url = f"/api/wishes/{wish_id}/review/"
        self.assertEqual(self.client_for(self.alice).post(url, {"status": "approved"}, format="json").status_code, 403)
        self.assertEqual(self.admin_post(url, {"status": "planted"}).status_code, 400)
        res = self.admin_post(url, {"status": "rejected"})
        self.assertEqual(res.json()["reviewed_by_name"], "管理員")
        self.assertEqual(self.admin_post(url, {"status": "approved"}).status_code, 400)

    def test_assign_requires_approved_and_service_area(self):
        pending = self.create_wish().json()["wish_id"]
        self.assertEqual(self.admin_post(f"/api/wishes/{pending}/assign/", {"worker_id": self.w_brooklyn.pk}).status_code, 400)

        wish_id = self.approved_wish()
        url = f"/api/wishes/{wish_id}/assign/"
        self.assertEqual(self.admin_post(url, {"worker_id": self.w_manhattan.pk}).status_code, 400)  # 範圍外
        self.assertEqual(self.admin_post(url, {"worker_id": self.alice.pk}).status_code, 400)  # 不是維護人員
        res = self.admin_post(url, {"worker_id": self.w_brooklyn.pk})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["worker_name"], "Brooklyn Worker")

    def test_plant_creates_tree(self):
        wish_id = self.approved_wish()
        self.admin_post(f"/api/wishes/{wish_id}/assign/", {"worker_id": self.w_brooklyn.pk})
        url = f"/api/wishes/{wish_id}/plant/"
        body = {"tree_id": 500, "zipcode": "11201", "address": ""}

        self.assertEqual(self.client_for(self.w_manhattan).post(url, body, format="json").status_code, 403)
        self.assertEqual(self.client_for(self.alice).post(url, body, format="json").status_code, 403)
        worker = self.client_for(self.w_brooklyn)
        self.assertEqual(worker.post(url, {**body, "tree_id": 1}, format="json").status_code, 400)  # 編號已存在
        self.assertEqual(worker.post(url, {**body, "zipcode": "99999"}, format="json").status_code, 400)

        res = worker.post(url, body, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["status"], "planted")
        self.assertEqual(res.json()["new_tree_id"], 500)
        tree = Tree.objects.get(pk=500)
        self.assertEqual(tree.species_id, "red maple")
        self.assertEqual(tree.address, "Near 1 Court St")
        self.assertTrue(tree.adoption_open)
        self.assertEqual(str(tree.latitude), "40.691235")
        self.assertEqual(worker.post(url, {**body, "tree_id": 501}, format="json").status_code, 400)  # 已種植

        self.assertEqual(self.client_for(self.w_brooklyn).get("/api/wishes/?assigned_to_me=true").json()["count"], 1)
        self.assertEqual(self.client_for(self.alice).get(f"/api/wishes/{wish_id}/").status_code, 200)
        self.assertEqual(self.client_for(self.bob).get(f"/api/wishes/{wish_id}/").status_code, 403)

    def test_plant_rejects_duplicate_coordinates(self):
        wish_id = self.approved_wish()
        self.admin_post(f"/api/wishes/{wish_id}/assign/", {"worker_id": self.w_brooklyn.pk})
        res = self.client_for(self.w_brooklyn).post(f"/api/wishes/{wish_id}/plant/", {
            "tree_id": 500, "zipcode": "11201", "latitude": 40.69, "longitude": -73.99}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(WishRequest.objects.get(pk=wish_id).status, "approved")


class WishMapApiTests(TestCase):
    def setUp(self):
        SpeciesTrait.objects.create(spc_common="ginkgo")
        self.alice = User.objects.create_user("alice@example.com", "pw", name="Alice")
        self.bob = User.objects.create_user("bob@example.com", "pw", name="Bob")
        self.client = APIClient()
        WishRequest.objects.create(requester=self.alice, wished_species_id="ginkgo", address="1 Main St",
                                   lat="40.700000", lng="-73.900000")
        WishRequest.objects.create(requester=self.alice, wished_species_id="ginkgo", address="2 Main St",
                                   lat="40.700100", lng="-73.900100", status="rejected")

    def test_requires_login(self):
        self.assertEqual(self.client.get("/api/wishes/map/").status_code, 403)

    def test_lists_active_wishes_without_personal_data(self):
        self.client.force_authenticate(self.bob)
        rows = self.client.get("/api/wishes/map/", {"bbox": "40.6,-74,40.8,-73.8"}).json()
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["mine"])
        self.assertNotIn("address", rows[0])
        self.assertNotIn("requester_name", rows[0])
        self.assertEqual(self.client.get("/api/wishes/map/", {"bbox": "0,0,1,1"}).json(), [])
        self.client.force_authenticate(self.alice)
        self.assertTrue(self.client.get("/api/wishes/map/").json()[0]["mine"])
