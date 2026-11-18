from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from adoptions.models import Adoption, AdoptionApplication, CareLog, Suspension, Violation
from trees.models import Tree, Zipcode

User = get_user_model()


class AdoptionConstraintTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("u@example.com", "pw", name="認養人")
        self.admin = User.objects.create_superuser("a@example.com", "pw", name="管理員")
        zipcode = Zipcode.objects.create(zipcode="11201", borough="Brooklyn")
        tree = Tree.objects.create(tree_id=1, zipcode=zipcode, address="1 Main St", latitude=40.7, longitude=-73.9)
        app = AdoptionApplication.objects.create(user=self.user, tree=tree, status="approved")
        self.adoption = Adoption.objects.create(application=app)

    def test_suspension_reference_requires_suspended_reason(self):
        susp = Suspension.objects.create(user=self.user, reason="違規過多", suspended_by=self.admin)
        a = self.adoption
        a.released_at, a.end_reason, a.suspension = timezone.now(), "voluntary", susp
        with self.assertRaises(IntegrityError), transaction.atomic():
            a.save()
        a.end_reason = "suspended"
        a.save()

    def test_release_requires_reason(self):
        self.adoption.released_at = timezone.now()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.adoption.save()

    def test_points_checks(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            CareLog.objects.create(adoption=self.adoption, work_date="2026-01-01", content="澆水", points_earned=-1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Violation.objects.create(adoption=self.adoption, reason="未提交", points_deducted=0, recorded_by=self.admin)
