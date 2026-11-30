from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import SpeciesTrait, Tree, Zipcode


class ReferenceDataApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user("user@example.com", "password", name="User")
        cls.admin = User.objects.create_superuser("admin@example.com", "password", name="Admin")
        Zipcode.objects.create(zipcode="00501", borough="Manhattan")
        Zipcode.objects.create(zipcode="10001", borough="Manhattan")
        Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        SpeciesTrait.objects.create(
            spc_common="london planetree", mature_height="22.5", root_aggressiveness="medium", near_wire_ok=False
        )
        SpeciesTrait.objects.create(
            spc_common="red maple/Acer", mature_height=None, root_aggressiveness=None, near_wire_ok=True
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_zipcode_list_and_borough_filter(self):
        response = self.client.get(reverse("zipcode-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            [
                {"zipcode": "00501", "borough": "Manhattan", "tree_count": 0},
                {"zipcode": "10001", "borough": "Manhattan", "tree_count": 0},
                {"zipcode": "11201", "borough": "Brooklyn", "tree_count": 0},
            ],
        )
        filtered = self.client.get(reverse("zipcode-list"), {"borough": "manhattan"})
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual([item["zipcode"] for item in filtered.json()], ["00501", "10001"])
        self.assertEqual(self.client.get(reverse("zipcode-list"), {"borough": "unknown"}).json(), [])

    def test_zipcode_detail_and_missing(self):
        response = self.client.get(reverse("zipcode-detail", args=["00501"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"zipcode": "00501", "borough": "Manhattan", "tree_count": 0})
        self.assertEqual(self.client.get(reverse("zipcode-detail", args=["99999"])).status_code, 404)

    def test_species_list_and_case_insensitive_search(self):
        response = self.client.get(reverse("species-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            [
                {
                    "spc_common": "london planetree",
                    "mature_height": 22.5,
                    "root_aggressiveness": "medium",
                    "near_wire_ok": False,
                },
                {
                    "spc_common": "red maple/Acer",
                    "mature_height": None,
                    "root_aggressiveness": None,
                    "near_wire_ok": True,
                },
            ],
        )
        filtered = self.client.get(reverse("species-list"), {"search": "MAPLE"})
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual([item["spc_common"] for item in filtered.json()], ["red maple/Acer"])
        self.assertEqual(self.client.get(reverse("species-list"), {"search": "unknown"}).json(), [])

    def test_species_detail_and_missing(self):
        response = self.client.get(reverse("species-detail", args=["red maple/Acer"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"spc_common": "red maple/Acer", "mature_height": None, "root_aggressiveness": None, "near_wire_ok": True},
        )
        self.assertEqual(self.client.get(reverse("species-detail", args=["missing species"])).status_code, 404)

    def test_reference_data_is_public_for_guest_reports(self):
        # 未登入也能回報問題，因此主檔與路樹查詢公開唯讀
        urls = [
            reverse("zipcode-list"),
            reverse("zipcode-detail", args=["00501"]),
            reverse("species-list"),
            reverse("species-detail", args=["london planetree"]),
        ]
        self.client.logout()
        for url in urls:
            with self.subTest(user="anonymous", url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_reference_data_is_read_only_for_users_and_admins(self):
        cases = [
            ("post", reverse("zipcode-list"), {"zipcode": "99999", "borough": "Other"}),
            ("put", reverse("zipcode-detail", args=["00501"]), {"zipcode": "00501", "borough": "Other"}),
            ("patch", reverse("zipcode-detail", args=["00501"]), {"borough": "Other"}),
            ("delete", reverse("zipcode-detail", args=["00501"]), {}),
            ("post", reverse("species-list"), {"spc_common": "new species", "near_wire_ok": True}),
            ("put", reverse("species-detail", args=["london planetree"]), {"near_wire_ok": True}),
            ("patch", reverse("species-detail", args=["london planetree"]), {"near_wire_ok": True}),
            ("delete", reverse("species-detail", args=["london planetree"]), {}),
        ]
        for user in (self.user, self.admin):
            self.client.force_login(user)
            for method, url, data in cases:
                with self.subTest(role=user.role, method=method, url=url):
                    response = getattr(self.client, method)(url, data, content_type="application/json")
                    self.assertEqual(response.status_code, 405)
            self.assertEqual(self.client.get(reverse("zipcode-list")).status_code, 200)
            self.assertEqual(self.client.get(reverse("species-list")).status_code, 200)

        self.assertEqual(Zipcode.objects.get(pk="00501").borough, "Manhattan")
        self.assertEqual(Zipcode.objects.count(), 3)
        self.assertFalse(SpeciesTrait.objects.get(pk="london planetree").near_wire_ok)
        self.assertEqual(SpeciesTrait.objects.count(), 2)


class TreeApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user("tree-user@example.com", "password", name="User")
        cls.worker = User.objects.create_user("tree-worker@example.com", "password", name="Worker", role="worker")
        cls.admin = User.objects.create_superuser("tree-admin@example.com", "password", name="Admin")
        cls.zip1 = Zipcode.objects.create(zipcode="10001", borough="Manhattan")
        cls.zip2 = Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        cls.species = SpeciesTrait.objects.create(spc_common="red maple")
        cls.other_species = SpeciesTrait.objects.create(spc_common="oak")
        cls.tree = Tree.objects.create(
            tree_id=1, zipcode=cls.zip1, species=cls.species, address="1 Main St", latitude="40.700000",
            longitude="-73.900000", status="Alive", health="Good", adoption_open=True,
        )
        cls.other = Tree.objects.create(
            tree_id=2, zipcode=cls.zip2, species=cls.other_species, address="2 Main St", latitude="40.800000",
            longitude="-73.800000", status="Dead", health="Poor", adoption_open=False,
        )
        cls.removed = Tree.objects.create(
            tree_id=3, zipcode=cls.zip1, address="3 Main St", latitude="40.900000", longitude="-73.700000",
            is_active=False, removed_at=timezone.now(),
        )

    def setUp(self):
        self.client.force_login(self.user)
        self.list_url = reverse("tree-list")
        self.detail_url = reverse("tree-detail", args=[1])
        self.deactivate_url = reverse("tree-deactivate", args=[1])

    def create_data(self):
        return {"tree_id": 4, "spc_common": "red maple", "zipcode": "10001", "address": "4 Main St",
                "latitude": "40.700001", "longitude": "-73.900001"}

    def test_list_pagination_and_detail(self):
        response = self.client.get(self.list_url, {"page_size": 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 2)
        self.assertEqual([tree["tree_id"] for tree in response.json()["results"]], [1])
        self.assertIsNotNone(response.json()["next"])
        second = self.client.get(self.list_url, {"page_size": 1, "page": 2})
        self.assertEqual([tree["tree_id"] for tree in second.json()["results"]], [2])
        detail = self.client.get(self.detail_url)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["spc_common"], "red maple")
        self.assertEqual(detail.json()["zipcode"], "10001")
        self.assertEqual(detail.json()["borough"], "Manhattan")
        self.assertEqual(detail.json()["latitude"], 40.7)
        self.assertEqual(detail.json()["health"], "Good")
        self.assertFalse(detail.json()["root_stone"])
        self.assertTrue(detail.json()["adoption_open"])
        self.assertEqual(self.client.get(reverse("tree-detail", args=[999])).status_code, 404)

    def test_list_filters(self):
        for params, expected in (
            ({"zipcode": "10001"}, [1]), ({"borough": "BROOKLYN"}, [2]),
            ({"spc_common": "red maple"}, [1]), ({"status": "Dead"}, [2]),
            ({"health": "Good"}, [1]), ({"adoption_open": "false"}, [2]),
            ({"zipcode": "10001", "health": "Good", "adoption_open": "true"}, [1]),
        ):
            with self.subTest(params=params):
                response = self.client.get(self.list_url, params)
                self.assertEqual(response.status_code, 200)
                self.assertEqual([tree["tree_id"] for tree in response.json()["results"]], expected)
        self.assertEqual(self.client.get(self.list_url, {"adoption_open": "invalid"}).status_code, 400)
        self.assertEqual(self.client.get(self.list_url, {"is_active": "invalid"}).status_code, 400)

    def test_page_size_is_capped(self):
        Tree.objects.bulk_create([
            Tree(tree_id=tree_id, zipcode=self.zip1, address="Extra", latitude="40.700000", longitude="-73.900000")
            for tree_id in range(4, 109)
        ])
        response = self.client.get(self.list_url, {"page_size": 10000})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 107)
        self.assertEqual(len(response.json()["results"]), 100)
        self.assertIsNotNone(response.json()["next"])

    def test_tree_list_query_count_does_not_grow_with_results(self):
        Tree.objects.bulk_create([
            Tree(tree_id=tree_id, zipcode=self.zip1, species=self.species, address="Extra",
                 latitude="40.700000", longitude="-73.900000")
            for tree_id in range(4, 24)
        ])
        with CaptureQueriesContext(connection) as one:
            self.assertEqual(self.client.get(self.list_url, {"page_size": 1}).status_code, 200)
        with CaptureQueriesContext(connection) as many:
            response = self.client.get(self.list_url, {"page_size": 50})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json()["results"]), 22)
        self.assertEqual(len(one), len(many))
        print(f"\nTREE_LIST_QUERY_COUNT: one={len(one)}, many={len(many)}", flush=True)
        tree_selects = [query["sql"] for query in many.captured_queries
                        if 'FROM "trees"' in query["sql"] and not query["sql"].lstrip().upper().startswith("SELECT COUNT")]
        self.assertEqual(len(tree_selects), 1)
        self.assertIn('JOIN "zipcode"', tree_selects[0])

    def test_inactive_visibility_is_role_controlled(self):
        inactive_url = reverse("tree-detail", args=[3])
        for user in (self.user, self.worker):
            self.client.force_login(user)
            self.assertEqual(self.client.get(inactive_url).status_code, 404)
            self.assertEqual(self.client.get(self.list_url, {"is_active": "false"}).status_code, 403)
            self.assertEqual(self.client.get(inactive_url, {"is_active": "false"}).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.list_url).json()["count"], 2)
        inactive = self.client.get(self.list_url, {"is_active": "false"})
        self.assertEqual([tree["tree_id"] for tree in inactive.json()["results"]], [3])
        self.assertEqual(self.client.get(inactive_url).status_code, 200)

    def test_admin_create_and_duplicate_tree_id(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.list_url, self.create_data(), content_type="application/json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["tree_id"], 4)
        self.assertTrue(response.json()["is_active"])
        self.assertIsNone(response.json()["removed_at"])
        self.assertEqual(Tree.objects.get(pk=4).species_id, "red maple")
        self.assertEqual(self.client.post(self.list_url, self.create_data(), content_type="application/json").status_code, 400)
        duplicate_inactive = {**self.create_data(), "tree_id": 3}
        self.assertEqual(self.client.post(self.list_url, duplicate_inactive, content_type="application/json").status_code, 400)
        without_id = self.create_data()
        del without_id["tree_id"]
        self.assertEqual(self.client.post(self.list_url, without_id, content_type="application/json").status_code, 400)

    def test_non_admin_cannot_create_update_or_deactivate(self):
        for user in (self.user, self.worker):
            self.client.force_login(user)
            with self.subTest(role=user.role):
                self.assertEqual(self.client.post(self.list_url, self.create_data(), content_type="application/json").status_code, 403)
                self.assertEqual(self.client.patch(self.detail_url, {"address": "changed"}, content_type="application/json").status_code, 403)
                self.assertEqual(self.client.post(self.deactivate_url).status_code, 403)
        self.tree.refresh_from_db()
        self.assertEqual(self.tree.address, "1 Main St")
        self.assertTrue(self.tree.is_active)
        self.assertFalse(Tree.objects.filter(pk=4).exists())

    def test_admin_patch_and_protected_fields(self):
        self.client.force_login(self.admin)
        data = {"address": "New address", "spc_common": "oak", "zipcode": "11201", "status": "Stump",
                "health": None, "root_stone": True, "trunk_wire": True, "brch_light": True,
                "brch_shoe": True, "adoption_open": False}
        response = self.client.patch(self.detail_url, data, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.tree.refresh_from_db()
        self.assertEqual((self.tree.address, self.tree.species_id, self.tree.zipcode_id), ("New address", "oak", "11201"))
        self.assertEqual(self.tree.status, "Stump")
        self.assertIsNone(self.tree.health)
        self.assertTrue(self.tree.root_stone and self.tree.trunk_wire and self.tree.brch_light and self.tree.brch_shoe)
        self.assertFalse(self.tree.adoption_open)
        response = self.client.patch(self.detail_url, {"tree_id": 4}, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        # 前端編輯表單會把整筆 Tree（含唯讀欄位）送回；唯讀欄位一律忽略，不能藉此停用或還原路樹
        for field, value in (("is_active", False), ("removed_at", "2026-01-01T00:00:00Z"), ("borough", "X")):
            with self.subTest(field=field):
                response = self.client.patch(self.detail_url, {field: value}, content_type="application/json")
                self.assertEqual(response.status_code, 200)
        self.tree.refresh_from_db()
        self.assertTrue(self.tree.is_active)
        self.assertIsNone(self.tree.removed_at)

    def test_invalid_foreign_keys_values_and_coordinates(self):
        self.client.force_login(self.admin)
        for field, value in (
            ("zipcode", "99999"), ("spc_common", "unknown"), ("status", "unknown"), ("health", "unknown"),
            ("health", ""), ("latitude", "90.000001"), ("latitude", "-90.000001"),
            ("longitude", "180.000001"), ("longitude", "-180.000001"), ("address", ""), ("unknown_field", 1),
        ):
            with self.subTest(field=field, value=value):
                response = self.client.post(self.list_url, {**self.create_data(), field: value}, content_type="application/json")
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())
                self.assertFalse(Tree.objects.filter(pk=4).exists())
        for data in ({"zipcode": "99999"}, {"spc_common": "unknown"}, {"status": "unknown"},
                     {"health": ""}, {"latitude": "90.000001"}, {"longitude": "-180.000001"}):
            with self.subTest(patch=data):
                self.assertEqual(self.client.patch(self.detail_url, data, content_type="application/json").status_code, 400)
        self.tree.refresh_from_db()
        self.assertEqual(self.tree.zipcode_id, "10001")
        self.assertEqual(self.tree.health, "Good")

    def test_soft_delete_preserves_history_and_is_idempotent(self):
        from adoptions.models import Adoption, AdoptionApplication, CareLog
        from tickets.models import IssueTicket
        from wishes.models import WishRequest

        ticket = IssueTicket.objects.create(tree=self.tree, issue_type="branch")
        application = AdoptionApplication.objects.create(user=self.user, tree=self.tree, status="approved")
        adoption = Adoption.objects.create(application=application)
        log = CareLog.objects.create(adoption=adoption, work_date="2026-01-01", content="care")
        wish = WishRequest.objects.create(
            requester=self.user, wished_species=self.species, new_tree=self.tree, status="planted", address="wish",
            lat="40.700000", lng="-73.900000",
        )
        self.client.force_login(self.admin)
        response = self.client.post(self.deactivate_url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_active"])
        removed_at = parse_datetime(response.json()["removed_at"])
        self.assertTrue(timezone.is_aware(removed_at))
        self.assertEqual(self.client.post(self.deactivate_url).json()["removed_at"], response.json()["removed_at"])
        self.tree.refresh_from_db()
        self.assertEqual(self.tree.removed_at, removed_at)
        self.assertEqual(IssueTicket.objects.get(pk=ticket.pk).tree_id, self.tree.pk)
        self.assertEqual(AdoptionApplication.objects.get(pk=application.pk).tree_id, self.tree.pk)
        # 進行中的認養一併結束（end_reason = tree_removed），但紀錄保留
        adoption.refresh_from_db()
        self.assertEqual(adoption.end_reason, "tree_removed")
        self.assertIsNotNone(adoption.released_at)
        self.assertFalse(self.tree.adoption_open)
        self.assertTrue(CareLog.objects.filter(pk=log.pk).exists())
        self.assertEqual(WishRequest.objects.get(pk=wish.pk).new_tree_id, self.tree.pk)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.detail_url).status_code, 404)
        self.assertEqual(self.client.get(self.list_url).json()["count"], 1)

    def test_deactivation_fills_missing_timestamp_on_existing_inactive_record(self):
        Tree.objects.filter(pk=3).update(removed_at=None)
        self.client.force_login(self.admin)
        url = reverse("tree-deactivate", args=[3])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_active"])
        self.assertIsNotNone(response.json()["removed_at"])
        self.assertEqual(self.client.post(url).json()["removed_at"], response.json()["removed_at"])

    def test_admin_forbids_single_and_bulk_hard_delete(self):
        from django.contrib import admin
        from django.test import RequestFactory

        self.client.force_login(self.admin)
        # API 的 DELETE 為軟刪除
        self.assertEqual(self.client.delete(self.detail_url).status_code, 200)
        self.assertFalse(Tree.objects.get(pk=self.tree.pk).is_active)
        delete_url = reverse("admin:trees_tree_delete", args=[self.tree.pk])
        self.assertEqual(self.client.get(delete_url).status_code, 403)
        self.assertEqual(self.client.post(delete_url, {"post": "yes"}).status_code, 403)
        request = RequestFactory().get("/admin/trees/tree/")
        request.user = self.admin
        self.assertNotIn("delete_selected", admin.site._registry[Tree].get_actions(request))
        self.client.post(reverse("admin:trees_tree_changelist"),
                         {"action": "delete_selected", "_selected_action": ["1", "2"], "post": "yes"})
        self.assertEqual(Tree.objects.count(), 3)

    def test_admin_soft_delete_action_and_readonly_fields(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("admin:trees_tree_changelist"),
                                    {"action": "deactivate_selected", "_selected_action": ["1", "2"]})
        self.assertEqual(response.status_code, 302)
        self.tree.refresh_from_db()
        self.other.refresh_from_db()
        self.assertFalse(self.tree.is_active)
        self.assertFalse(self.other.is_active)
        self.assertIsNotNone(self.tree.removed_at)
        before = self.tree.removed_at
        self.client.post(reverse("admin:trees_tree_changelist"),
                         {"action": "deactivate_selected", "_selected_action": ["1"]})
        self.tree.refresh_from_db()
        self.assertEqual(self.tree.removed_at, before)

        response = self.client.post(reverse("admin:trees_tree_change", args=[1]), {
            "tree_id": 55, "species": "red maple", "zipcode": "10001", "address": "Changed in admin",
            "latitude": "40.700000", "longitude": "-73.900000", "status": "Alive", "health": "Good",
            "is_active": "on", "removed_at": "", "adoption_open": "on",
        })
        self.assertEqual(response.status_code, 302)
        self.tree.refresh_from_db()
        self.assertEqual(self.tree.address, "Changed in admin")
        self.assertFalse(self.tree.is_active)
        self.assertEqual(self.tree.removed_at, before)
        self.assertFalse(Tree.objects.filter(pk=55).exists())

    def test_admin_rejects_invalid_geographic_coordinates(self):
        self.client.force_login(self.admin)
        url = reverse("admin:trees_tree_change", args=[1])
        base = {
            "species": "red maple", "zipcode": "10001", "address": "1 Main St",
            "latitude": "40.700000", "longitude": "-73.900000", "status": "Alive", "health": "Good",
            "adoption_open": "on",
        }
        for field, value in (("latitude", "91.000000"), ("latitude", "-91.000000"),
                             ("longitude", "181.000000"), ("longitude", "-181.000000")):
            with self.subTest(field=field, value=value):
                response = self.client.post(url, {**base, field: value})
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["adminform"].form.errors)
                self.tree.refresh_from_db()
                self.assertEqual(str(self.tree.latitude), "40.700000")
                self.assertEqual(str(self.tree.longitude), "-73.900000")

    def test_session_authentication_csrf_and_disabled_account(self):
        # 路樹查詢公開唯讀（未登入也能回報問題）；寫入仍需管理員
        self.client.logout()
        self.assertEqual(self.client.get(self.list_url).status_code, 200)
        self.assertEqual(self.client.get(self.detail_url).status_code, 200)
        self.assertEqual(self.client.post(self.list_url, self.create_data(), content_type="application/json").status_code, 403)
        self.client.force_login(self.user)
        self.user.account_status = "disabled"
        self.user.save(update_fields=["account_status"])
        self.assertEqual(self.client.get(self.list_url, {"is_active": "false"}).status_code, 403)

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post(self.list_url, self.create_data(), content_type="application/json").status_code, 403)
        self.assertEqual(client.patch(self.detail_url, {"health": "Fair"}, content_type="application/json").status_code, 403)
        self.assertEqual(client.post(self.deactivate_url).status_code, 403)
        client.get("/api/csrf/")
        token = client.cookies["csrftoken"].value
        response = client.post(self.list_url, self.create_data(), content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(client.patch(self.detail_url, {"health": "Fair"}, content_type="application/json", HTTP_X_CSRFTOKEN=token).status_code, 200)
        self.assertEqual(client.post(self.deactivate_url, HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_disabled_admin_session_cannot_read_or_write(self):
        self.client.force_login(self.admin)
        self.admin.account_status = "disabled"
        self.admin.save(update_fields=["account_status"])
        # 停用帳號的 session 視同未登入：只能看公開資料，不能查停用的路樹或寫入
        self.assertEqual(self.client.get(self.list_url, {"is_active": "all"}).status_code, 403)
        self.assertEqual(self.client.post(self.list_url, self.create_data(), content_type="application/json").status_code, 403)
        self.assertEqual(self.client.patch(self.detail_url, {"health": "Fair"}, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.post(self.deactivate_url).status_code, 403)
        self.tree.refresh_from_db()
        self.assertTrue(self.tree.is_active)
        self.assertEqual(self.tree.health, "Good")


class TreeMapApiTests(TestCase):
    """GET /api/trees/map/：依地圖範圍（bbox）檢索路樹。"""

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser("map-admin@example.com", "pw", name="Admin")
        z = Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        Tree.objects.create(tree_id=1, zipcode=z, address="1 Main St", latitude=40.700000, longitude=-73.990000)
        Tree.objects.create(tree_id=2, zipcode=z, address="2 Main St", latitude=40.800000, longitude=-73.950000)
        Tree.objects.create(
            tree_id=3, zipcode=z, address="3 Main St", latitude=40.710000, longitude=-73.980000, is_active=False
        )

    def ids(self, client=None, **params):
        response = (client or self.client).get(reverse("tree-map"), params)
        self.assertEqual(response.status_code, 200, response.content)
        return [t["tree_id"] for t in response.json()["results"]]

    def test_bbox_filters_and_hides_inactive(self):
        self.assertEqual(self.ids(bbox="40.69,-74.0,40.72,-73.97"), [1])
        self.assertEqual(self.ids(), [1, 2])

    def test_inactive_only_for_admin(self):
        self.assertEqual(self.client.get(reverse("tree-map"), {"is_active": "all"}).status_code, 403)
        client = Client()
        client.force_login(self.admin)
        self.assertEqual(self.ids(client, is_active="all"), [1, 2, 3])

    def test_limit_and_truncated(self):
        body = self.client.get(reverse("tree-map"), {"limit": 1}).json()
        self.assertEqual(body["count"], 1)
        self.assertTrue(body["truncated"])
        tree = body["results"][0]
        self.assertEqual(tree["latitude"], 40.7)
        self.assertEqual(
            set(tree),
            {"tree_id", "latitude", "longitude", "spc_common", "address", "zipcode", "status", "health",
             "adoption_open", "is_active", "is_adopted", "open_ticket_count"},
        )

    def test_shares_list_filters(self):
        self.assertEqual(self.ids(search="2 Main"), [2])

    def test_invalid_bbox(self):
        self.assertEqual(self.client.get(reverse("tree-map"), {"bbox": "a,b"}).status_code, 400)
        self.assertEqual(self.client.get(reverse("tree-map"), {"bbox": "50,0,40,1"}).status_code, 400)
        # 列表也接受 bbox
        self.assertEqual(self.client.get(reverse("tree-list"), {"bbox": "40.69,-74.0,40.72,-73.97"}).json()["count"], 1)


class ZipcodeGeoApiTests(TestCase):
    def test_geo_fields_from_active_trees(self):
        z = Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        Zipcode.objects.create(zipcode="10001", borough="Manhattan")
        Tree.objects.create(tree_id=1, zipcode=z, address="a", latitude=40.0, longitude=-74.0)
        Tree.objects.create(tree_id=2, zipcode=z, address="b", latitude=40.2, longitude=-73.8)
        Tree.objects.create(tree_id=3, zipcode=z, address="c", latitude=50.0, longitude=-60.0, is_active=False)
        rows = {r["zipcode"]: r for r in self.client.get(reverse("zipcode-list"), {"geo": "true"}).json()}
        brooklyn = rows["11201"]
        self.assertAlmostEqual(brooklyn["center_lat"], 40.1)
        self.assertAlmostEqual(brooklyn["center_lng"], -73.9)
        self.assertEqual(brooklyn["tree_count"], 2)
        self.assertIsNone(rows["10001"]["center_lat"])
        # 未帶 geo 時維持原本的欄位
        plain = self.client.get(reverse("zipcode-list")).json()[0]
        self.assertEqual(set(plain), {"zipcode", "borough", "tree_count"})
