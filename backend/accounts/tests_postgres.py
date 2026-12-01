import threading
import time
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, close_old_connections, connection, connections, transaction
from django.test import Client, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from accounts.models import Worker, WorkerArea
from accounts.serializers import WorkerAreaUpdateSerializer
from trees.models import SpeciesTrait, Tree, Zipcode


@skipUnlessDBFeature("has_select_for_update_nowait")
class PostgreSQLIntegrationTests(TransactionTestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser("pg-admin@example.com", "pw", name="Admin")
        self.worker_user = User.objects.create_user("pg-worker@example.com", "pw", name="Worker", role="worker")
        self.worker = Worker.objects.create(user=self.worker_user, employment_type="staff")
        self.zip1 = Zipcode.objects.create(zipcode="10001", borough="Manhattan")
        self.zip2 = Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        self.species = SpeciesTrait.objects.create(spc_common="maple")
        self.tree = Tree.objects.create(tree_id=1, zipcode=self.zip1, species=self.species, address="Original",
                                        latitude="40.700000", longitude="-73.900000")

    def test_postgres_schema_constraints_types_and_rollback(self):
        self.assertEqual(connection.vendor, "postgresql")
        with connection.cursor() as cursor:
            area_constraints = connection.introspection.get_constraints(cursor, "worker_area")
            user_constraints = connection.introspection.get_constraints(cursor, "users")
            worker_constraints = connection.introspection.get_constraints(cursor, "worker")
            zipcode_constraints = connection.introspection.get_constraints(cursor, "zipcode")
            species_constraints = connection.introspection.get_constraints(cursor, "species_trait")
            tree_constraints = connection.introspection.get_constraints(cursor, "trees")
            self.assertTrue(any(c["primary_key"] and c["columns"] == ["user_id", "zipcode"]
                                for c in area_constraints.values()))
            self.assertTrue(any(c["foreign_key"] == ("worker", "user_id") for c in area_constraints.values()))
            self.assertTrue(any(c["foreign_key"] == ("zipcode", "zipcode") for c in area_constraints.values()))
            self.assertTrue(any(c["unique"] and c["columns"] == ["email"] for c in user_constraints.values()))
            self.assertTrue(any(c["primary_key"] and c["columns"] == ["user_id"] for c in worker_constraints.values()))
            self.assertTrue(any(c["foreign_key"] == ("users", "user_id") for c in worker_constraints.values()))
            self.assertTrue(any(c["primary_key"] and c["columns"] == ["zipcode"] for c in zipcode_constraints.values()))
            self.assertTrue(any(c["primary_key"] and c["columns"] == ["spc_common"] for c in species_constraints.values()))
            self.assertTrue(any(c["primary_key"] and c["columns"] == ["tree_id"] for c in tree_constraints.values()))
            self.assertTrue(any(c["foreign_key"] == ("species_trait", "spc_common") for c in tree_constraints.values()))
            self.assertTrue(any(c["foreign_key"] == ("zipcode", "zipcode") for c in tree_constraints.values()))
            self.assertTrue(tree_constraints["trees_lat_lng_idx"]["index"])
            self.assertFalse(tree_constraints["trees_lat_lng_idx"]["unique"])
            self.assertTrue(any(c["index"] and c["columns"] == ["zipcode"] for c in tree_constraints.values()))
            self.assertTrue(any(c["index"] and c["columns"] == ["spc_common"] for c in tree_constraints.values()))
            self.assertTrue(tree_constraints["trees_status_valid"]["check"])
            self.assertTrue(tree_constraints["trees_health_valid"]["check"])
            cursor.execute("""
                SELECT column_name, data_type, numeric_precision, numeric_scale
                FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = 'trees'
                  AND column_name IN ('latitude', 'longitude', 'is_active', 'removed_at')
            """)
            columns = {row[0]: row[1:] for row in cursor.fetchall()}
        self.assertEqual(columns["latitude"], ("numeric", 9, 6))
        self.assertEqual(columns["longitude"], ("numeric", 9, 6))
        self.assertEqual(columns["is_active"][0], "boolean")
        self.assertEqual(columns["removed_at"][0], "timestamp with time zone")

        area = WorkerArea.objects.create(user=self.worker, zipcode=self.zip1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkerArea.objects.create(user=self.worker, zipcode=self.zip1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkerArea.objects.create(user=self.worker, zipcode_id="99999")
            with connection.cursor() as cursor:
                cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        with self.assertRaises(IntegrityError), transaction.atomic():
            get_user_model().objects.create(email=self.admin.email, name="Duplicate", password="!")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Tree.objects.create(tree_id=1, zipcode=self.zip1, address="Duplicate",
                                latitude="40.700000", longitude="-73.900000")
        self.assertTrue(WorkerArea.objects.filter(pk=area.pk).exists())

        self.tree.is_active = False
        self.tree.removed_at = timezone.now()
        self.tree.save(update_fields=["is_active", "removed_at"])
        self.tree.refresh_from_db()
        self.assertEqual(self.tree.latitude, Decimal("40.700000"))
        self.assertIs(self.tree.is_active, False)
        self.assertTrue(timezone.is_aware(self.tree.removed_at))

    def test_postgres_tree_filter_plan(self):
        Tree.objects.bulk_create([
            Tree(tree_id=tree_id, zipcode=self.zip1, species=self.species, address="sample",
                 latitude="40.700000", longitude="-73.900000")
            for tree_id in range(2, 2002)
        ])
        rare_species = SpeciesTrait.objects.create(spc_common="rare oak")
        Tree.objects.filter(pk=2001).update(
            zipcode=self.zip2, species=rare_species, status="Dead", health="Poor", adoption_open=False
        )
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE trees")
        filters = {
            "zipcode": {"zipcode_id": "11201"},
            "borough": {"zipcode__borough__iexact": "Brooklyn"},
            "species": {"species_id": "rare oak"},
            "status": {"status": "Dead"},
            "health": {"health": "Poor"},
            "adoption_open": {"adoption_open": False},
        }
        for name, lookup in filters.items():
            plan = Tree.objects.filter(is_active=True, **lookup).explain()
            self.assertTrue(plan)
            print("\nPOSTGRESQL_" + name.upper() + "_EXPLAIN:\n" + plan, flush=True)

    def run_competing_requests(self, first_user, first_method, first_url, first_data,
                               second_user, second_method, second_url, second_data, locked, release):
        pids = {}
        results = {}
        errors = {}
        first_ready, second_ready = threading.Event(), threading.Event()

        def request_in_thread(label, user, method, url, data, ready):
            try:
                close_old_connections()
                client = Client()
                client.force_login(user)
                with connections["default"].cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    pids[label] = cursor.fetchone()[0]
                ready.set()
                results[label] = getattr(client, method)(url, data, content_type="application/json").status_code
            except Exception as exc:
                errors[label] = exc
                ready.set()
            finally:
                connections.close_all()

        first = threading.Thread(name="unit5-first", target=request_in_thread,
                                 args=("first", first_user, first_method, first_url, first_data, first_ready), daemon=True)
        second = threading.Thread(name="unit5-second", target=request_in_thread,
                                  args=("second", second_user, second_method, second_url, second_data, second_ready), daemon=True)
        second_started = False
        try:
            first.start()
            self.assertTrue(first_ready.wait(10), "first request did not start")
            self.assertTrue(locked.wait(10), f"first request did not lock the row: {errors}")
            second.start()
            second_started = True
            self.assertTrue(second_ready.wait(10), "second request did not start")
            blocked = False
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and second.is_alive():
                with connection.cursor() as cursor:
                    cursor.execute("SELECT %s = ANY(pg_blocking_pids(%s))", [pids["first"], pids["second"]])
                    blocked = cursor.fetchone()[0]
                if blocked:
                    break
                threading.Event().wait(0.05)
            self.assertTrue(blocked, f"PostgreSQL did not report the expected row-lock wait: {results}, {errors}")
        finally:
            release.set()
            first.join(10)
            if second_started:
                second.join(10)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(errors, {})
        return results

    def test_worker_update_waits_for_admin_lock_then_respects_it(self):
        locked, release = threading.Event(), threading.Event()
        original = WorkerAreaUpdateSerializer.is_valid

        def gated_validation(serializer, *args, **kwargs):
            if threading.current_thread().name == "unit5-first":
                locked.set()
                if not release.wait(15):
                    raise TimeoutError("admin test gate timed out")
            return original(serializer, *args, **kwargs)

        with patch.object(WorkerAreaUpdateSerializer, "is_valid", new=gated_validation):
            results = self.run_competing_requests(
                self.admin, "put", reverse("worker-area", args=[self.worker_user.pk]), {"zipcodes": ["11201"]},
                self.worker_user, "put", reverse("my-area"), {"zipcodes": ["10001"]}, locked, release,
            )
        self.assertEqual(results, {"first": 200, "second": 403})
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.area_source, "admin")
        self.assertEqual(self.worker.area_set_by_id, self.admin.pk)
        self.assertEqual(list(self.worker.areas.values_list("zipcode_id", flat=True)), ["11201"])

    def test_tree_patch_waits_for_deactivation_and_preserves_soft_delete(self):
        locked, release = threading.Event(), threading.Event()
        original = Tree.save

        def gated_save(tree, *args, **kwargs):
            if threading.current_thread().name == "unit5-first" and kwargs.get("update_fields") == ["is_active", "removed_at", "adoption_open"]:
                locked.set()
                if not release.wait(15):
                    raise TimeoutError("tree test gate timed out")
            return original(tree, *args, **kwargs)

        with patch.object(Tree, "save", new=gated_save):
            results = self.run_competing_requests(
                self.admin, "post", reverse("tree-deactivate", args=[self.tree.pk]), {},
                self.admin, "patch", reverse("tree-detail", args=[self.tree.pk]), {"address": "Updated"},
                locked, release,
            )
        self.assertEqual(results, {"first": 200, "second": 200})
        self.tree.refresh_from_db()
        self.assertEqual(self.tree.address, "Updated")
        self.assertFalse(self.tree.is_active)
        self.assertIsNotNone(self.tree.removed_at)
