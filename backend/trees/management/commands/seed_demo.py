"""建立示範資料：python manage.py seed_demo [--trees 60] [--reset]"""

import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from trees.models import District, Inspection, MaintenanceTask, Road, Species, Tree

DISTRICTS = {
    "大安區": ["仁愛路四段", "敦化南路一段", "信義路三段"],
    "中正區": ["中山南路", "凱達格蘭大道"],
    "信義區": ["松仁路", "忠孝東路五段"],
}
SPECIES = [
    ("樟樹", "Cinnamomum camphora", 12),
    ("台灣欒樹", "Koelreuteria elegans", 12),
    ("榕樹", "Ficus microcarpa", 6),
    ("黑板樹", "Alstonia scholaris", 6),
    ("小葉欖仁", "Terminalia mantaly", 12),
    ("茄苳", "Bischofia javanica", 12),
]


class Command(BaseCommand):
    help = "建立行政區、路段、樹種、路樹、巡查紀錄與維護工單的示範資料"

    def add_arguments(self, parser):
        parser.add_argument("--trees", type=int, default=60)
        parser.add_argument("--reset", action="store_true", help="先刪除所有路樹相關資料")
        parser.add_argument("--seed", type=int, default=42)

    @transaction.atomic
    def handle(self, *args, trees, reset, seed, **options):
        rng = random.Random(seed)
        if reset:
            for model in (MaintenanceTask, Inspection, Tree, Road, Species, District):
                model.objects.all().delete()

        roads = []
        for i, (district_name, road_names) in enumerate(DISTRICTS.items(), start=1):
            district, _ = District.objects.get_or_create(name=district_name, defaults={"code": f"D{i:02d}"})
            for name in road_names:
                road, _ = Road.objects.get_or_create(
                    district=district, name=name, defaults={"length_m": rng.randrange(400, 2500, 50)}
                )
                roads.append(road)

        species = [
            Species.objects.get_or_create(
                common_name=name, defaults={"scientific_name": sci, "pruning_cycle_months": cycle}
            )[0]
            for name, sci, cycle in SPECIES
        ]

        today = timezone.localdate()
        start = Tree.objects.count()
        health_values = [h for h, _ in Tree.Health.choices if h != Tree.Health.DEAD]
        created = 0
        for n in range(start + 1, start + trees + 1):
            tree = Tree.objects.create(
                code=f"T{n:05d}",
                species=rng.choice(species),
                road=rng.choice(roads),
                latitude=Decimal("25.03") + Decimal(rng.randint(0, 3000)) / 100000,
                longitude=Decimal("121.52") + Decimal(rng.randint(0, 4000)) / 100000,
                height_m=Decimal(rng.randint(30, 180)) / 10,
                dbh_cm=Decimal(rng.randint(80, 900)) / 10,
                planted_on=today - timedelta(days=rng.randint(365, 365 * 30)),
            )
            created += 1
            inspected = today - timedelta(days=rng.randint(1, 180))
            health = rng.choices(health_values, weights=[7, 2, 1])[0]
            inspection = Inspection.objects.create(
                tree=tree,
                inspected_on=inspected,
                health=health,
                has_pests=rng.random() < 0.15,
                is_leaning=health == Tree.Health.DANGER,
                has_broken_branches=rng.random() < 0.1,
            )
            tree.health = health
            tree.save(update_fields=["health"])
            if health != Tree.Health.NORMAL or rng.random() < 0.2:
                MaintenanceTask.objects.create(
                    tree=tree,
                    inspection=inspection,
                    kind=MaintenanceTask.Kind.SUPPORT if health == Tree.Health.DANGER else rng.choice(
                        [MaintenanceTask.Kind.PRUNING, MaintenanceTask.Kind.PEST_CONTROL, MaintenanceTask.Kind.FERTILIZE]
                    ),
                    priority=MaintenanceTask.Priority.URGENT if health == Tree.Health.DANGER else rng.choice([1, 2, 3]),
                    scheduled_on=inspected + timedelta(days=rng.randint(7, 60)),
                )

        self.stdout.write(self.style.SUCCESS(f"已建立 {created} 株路樹的示範資料"))
