from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import SpeciesTrait, Zipcode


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
                {"zipcode": "00501", "borough": "Manhattan"},
                {"zipcode": "10001", "borough": "Manhattan"},
                {"zipcode": "11201", "borough": "Brooklyn"},
            ],
        )
        filtered = self.client.get(reverse("zipcode-list"), {"borough": "manhattan"})
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual([item["zipcode"] for item in filtered.json()], ["00501", "10001"])
        self.assertEqual(self.client.get(reverse("zipcode-list"), {"borough": "unknown"}).json(), [])

    def test_zipcode_detail_and_missing(self):
        response = self.client.get(reverse("zipcode-detail", args=["00501"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"zipcode": "00501", "borough": "Manhattan"})
        self.assertEqual(self.client.get(reverse("zipcode-detail", args=["99999"])).status_code, 404)

    def test_species_list_and_case_insensitive_search(self):
        response = self.client.get(reverse("species-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            [
                {
                    "spc_common": "london planetree",
                    "mature_height": "22.5",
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

    def test_anonymous_and_disabled_accounts_cannot_read(self):
        urls = [
            reverse("zipcode-list"),
            reverse("zipcode-detail", args=["00501"]),
            reverse("species-list"),
            reverse("species-detail", args=["london planetree"]),
        ]
        self.client.logout()
        for url in urls:
            with self.subTest(user="anonymous", url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.user)
        self.user.account_status = "disabled"
        self.user.save(update_fields=["account_status"])
        for url in urls:
            with self.subTest(user="disabled", url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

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
