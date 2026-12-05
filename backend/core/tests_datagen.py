"""模擬資料產生器（generate_data）與 311 對應規則的測試。"""

import random
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Q
from django.test import TestCase

from accounts.models import User, WorkerArea
from adoptions.models import Adoption, AdoptionApplication, CareLog
from core.datagen.nyc311 import map_complaint
from tickets.models import Assignment, IssueTicket, MaintResult
from trees.models import SpeciesTrait, Tree, Zipcode
from wishes.models import WishRequest


class MapComplaintTests(TestCase):
    def test_mapping(self):
        cases = {
            ("New Tree Request", "For One Address"): ("wish", None),
            ("Damaged Tree", "Branch Cracked and Will Fall"): ("report", "枝條斷裂"),
            ("Damaged Tree", "Tree Leaning/Uprooted"): ("report", "樹木傾倒"),
            ("Dead/Dying Tree", "Dead/Dying Tree"): ("report", "樹木枯死"),
            ("Overgrown Tree/Branches", "Blocking Street Sign"): ("report", "枝條遮蔽號誌"),
            ("Overgrown Tree/Branches", "Line Interference"): ("report", "枝條碰觸電線"),
            ("Overgrown Tree/Branches", "Hitting Building"): ("report", "枝條過長"),
            ("Root/Sewer/Sidewalk Condition", "Trees and Sidewalks Program"): ("report", "根部隆起"),
            ("Uprooted Stump", "Stump"): ("report", "樹樁殘留"),
            ("Illegal Tree Damage", "Tree Damaged"): ("report", "人為破壞"),
            ("Damaged Tree", "Insect Damage"): ("report", "病蟲害"),
            ("Noise - Residential", "Loud Music"): None,
        }
        for (ctype, desc), expected in cases.items():
            self.assertEqual(map_complaint(ctype, desc), expected, (ctype, desc))


class GenerateDataTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        rng = random.Random(0)
        Zipcode.objects.bulk_create([Zipcode(zipcode=z, borough=b) for z, b in [
            ("10025", "Manhattan"), ("10031", "Manhattan"), ("11215", "Brooklyn"), ("11201", "Brooklyn")]])
        SpeciesTrait.objects.bulk_create([
            SpeciesTrait(spc_common="London planetree", mature_height=25, root_aggressiveness="high"),
            SpeciesTrait(spc_common="Callery pear", mature_height=9, root_aggressiveness="low", near_wire_ok=True),
        ])
        centers = {"10025": (40.799, -73.966), "10031": (40.825, -73.949), "11215": (40.668, -73.986),
                   "11201": (40.694, -73.990)}
        trees = []
        for k in range(2000):
            z = list(centers)[k % 4]
            la, lo = centers[z]
            trees.append(Tree(
                tree_id=100000 + k, species_id=rng.choice(["London planetree", "Callery pear"]), zipcode_id=z,
                address=f"{rng.randint(1, 500)} BROADWAY", latitude=round(la + rng.gauss(0, 0.004), 6),
                longitude=round(lo + rng.gauss(0, 0.004), 6), status="Alive",
                health=rng.choice(["Good", "Fair", "Poor"]), trunk_wire=rng.random() < 0.1,
            ))
        Tree.objects.bulk_create(trees)

    def generate(self, **opts):
        out = StringIO()
        call_command("generate_data", scale=0.5, skip_behavior=True, stdout=out, **opts)
        return out.getvalue()

    def test_generates_consistent_data(self):
        self.generate()
        self.assertTrue(User.objects.filter(email="admin@example.com", role="admin").exists())
        self.assertTrue(User.objects.filter(email="user@example.com", role="general").exists())
        self.assertTrue(User.objects.filter(email="maintain@example.com", role="worker").exists())
        for model in (AdoptionApplication, Adoption, CareLog, IssueTicket, Assignment, MaintResult, WishRequest):
            self.assertGreater(model.objects.count(), 0, model.__name__)
        self.assertTrue(User.objects.get(email="user@example.com").check_password("demo1234"))

        # 認養中的樹不開放認養
        current = Adoption.objects.filter(released_at__isnull=True).values_list("application__tree_id", flat=True)
        self.assertFalse(Tree.objects.filter(tree_id__in=current, adoption_open=True).exists())
        # 每棵樹最多一位進行中的認養人
        self.assertEqual(len(current), len(set(current)))
        # 處理人員是負責該郵遞區號的維護人員，或該樹的認養人
        for a in Assignment.objects.select_related("ticket__tree", "assignee")[:300]:
            if a.assignee.role == "worker":
                self.assertTrue(WorkerArea.objects.filter(user_id=a.assignee_id, zipcode=a.ticket.tree.zipcode_id).exists())
            else:
                self.assertTrue(AdoptionApplication.objects.filter(
                    user=a.assignee, tree=a.ticket.tree, status="approved").exists())
        # 已結案的案件都有通過的維護結果
        resolved = IssueTicket.objects.filter(resolved_at__isnull=False)
        self.assertGreater(resolved.count(), 0)
        self.assertFalse(resolved.exclude(assignments__results__status="approved").exists())
        # 駁回的日誌沒有積分；審核者都是管理員
        self.assertFalse(CareLog.objects.filter(~Q(status="approved"), points_earned__gt=0).exists())
        self.assertFalse(CareLog.objects.filter(reviewed_by__isnull=False).exclude(reviewed_by__role="admin").exists())
        # 種植完成的許願新增了路樹
        for wish in WishRequest.objects.filter(status="planted"):
            self.assertIsNotNone(wish.new_tree_id)

    def test_requires_flush_and_keeps_imported_trees(self):
        self.generate()
        with self.assertRaises(CommandError):
            self.generate()
        planted = WishRequest.objects.filter(status="planted").count()
        self.assertEqual(Tree.objects.count(), 2000 + planted)
        self.generate(flush=True)
        self.assertEqual(Tree.objects.filter(tree_id__lt=102000).count(), 2000)
        self.assertEqual(User.objects.filter(email="admin@example.com").count(), 1)

    def test_same_seed_same_data(self):
        self.generate(seed=7)
        first = list(IssueTicket.objects.order_by("ticket_id").values_list("tree_id", "issue_type", "status")[:200])
        self.generate(seed=7, flush=True)
        second = list(IssueTicket.objects.order_by("ticket_id").values_list("tree_id", "issue_type", "status")[:200])
        self.assertEqual(first, second)
