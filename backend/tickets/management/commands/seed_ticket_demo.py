"""建立測試案件 API 用的示範資料（可重複執行，已存在者略過）。

    python manage.py seed_ticket_demo

建立：郵遞區號 10001、路樹 #900001 / #900002、
管理員 admin@demo.test、維護人員 worker@demo.test（服務 10001）、
一般使用者 user@demo.test、認養人 adopter@demo.test（認養 #900001）；密碼皆為 demo12345
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User, Worker, WorkerArea
from adoptions.models import Adoption, AdoptionApplication
from trees.models import Tree, Zipcode

PASSWORD = "demo12345"


class Command(BaseCommand):
    help = "建立問題案件 / 分派 / 維護結果 API 的測試資料"

    @transaction.atomic
    def handle(self, *args, **options):
        zipcode, _ = Zipcode.objects.get_or_create(zipcode="10001", defaults={"borough": "Manhattan"})
        tree1, _ = Tree.objects.get_or_create(
            tree_id=900001,
            defaults=dict(zipcode=zipcode, address="100 W 30th St", latitude="40.748800", longitude="-73.991900"),
        )
        tree2, _ = Tree.objects.get_or_create(
            tree_id=900002,
            defaults=dict(zipcode=zipcode, address="200 W 31st St", latitude="40.749500", longitude="-73.992500"),
        )

        def user(email, name, role):
            u = User.objects.filter(email=email).first()
            if u is None:
                u = User.objects.create_user(email, PASSWORD, name=name, role=role)
            return u

        admin = user("admin@demo.test", "示範管理員", "admin")
        worker = user("worker@demo.test", "示範維護人員", "worker")
        general = user("user@demo.test", "示範使用者", "general")
        adopter = user("adopter@demo.test", "示範認養人", "general")

        w, _ = Worker.objects.get_or_create(user=worker, defaults={"employment_type": "staff"})
        WorkerArea.objects.get_or_create(user=w, zipcode=zipcode)

        if not Adoption.objects.filter(application__tree=tree1, released_at__isnull=True).exists():
            app = AdoptionApplication.objects.create(user=adopter, tree=tree1, status="approved", reviewed_by=admin)
            Adoption.objects.create(application=app)

        self.stdout.write(self.style.SUCCESS("示範資料已就緒（密碼皆為 demo12345）"))
        for u in (admin, worker, general, adopter):
            self.stdout.write(f"  user_id={u.user_id:<4} {u.role:<8} {u.email}")
        self.stdout.write(f"  路樹：{tree1.tree_id}（有認養人）、{tree2.tree_id}；郵遞區號 10001")
