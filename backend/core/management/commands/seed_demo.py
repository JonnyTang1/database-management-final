"""載入示範資料（與前端 mock 模式相同的資料，涵蓋全部 18 個資料表）。

    python manage.py seed_demo            # 資料庫沒有任何路樹時才載入
    python manage.py seed_demo --flush    # 先清除所有業務資料（含使用者）再載入

資料來源：core/fixtures/demo_data.json，由 frontend/src/api/mock/data.ts 匯出。
檔案中的時間以 reference_date 為基準，載入時整體平移到今天，讓「3 天前提交」、「期限在明天」等
相對關係維持不變。示範帳號的密碼皆為 demo1234（見 frontend/src/api/mock/accounts.ts）。
"""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connection, transaction
from django.utils import timezone

from accounts.models import User, Worker, WorkerArea
from adoptions.models import Adoption, AdoptionApplication, CareLog, LogPhoto, Suspension, Violation
from tickets.models import Assignment, IssueTicket, MaintResult, ResultPhoto, TicketPhoto
from trees.models import SpeciesTrait, Tree, Zipcode
from wishes.models import WishRequest

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "demo_data.json"

# 依外鍵相依順序載入（fixture 的鍵 → model）
TABLES = [
    ("zipcodes", Zipcode),
    ("species", SpeciesTrait),
    ("users", User),
    ("workers", Worker),
    ("workerAreas", WorkerArea),
    ("trees", Tree),
    ("tickets", IssueTicket),
    ("ticketPhotos", TicketPhoto),
    ("assignments", Assignment),
    ("maintResults", MaintResult),
    ("resultPhotos", ResultPhoto),
    ("applications", AdoptionApplication),
    ("suspensions", Suspension),
    ("adoptions", Adoption),
    ("careLogs", CareLog),
    ("logPhotos", LogPhoto),
    ("violations", Violation),
    ("wishes", WishRequest),
]


def _shift(value, field, delta):
    if value is None:
        return None
    internal = field.get_internal_type()
    if internal == "DateTimeField":
        return datetime.fromisoformat(value.replace("Z", "+00:00")) + delta
    if internal == "DateField":
        return date.fromisoformat(value) + delta
    return value


def _build(model, row, delta):
    """fixture 的欄位名稱與資料表欄位（db_column）相同，依此對應到 model 欄位。"""
    by_column = {f.column: f for f in model._meta.concrete_fields}
    kwargs = {}
    password = None
    for key, value in row.items():
        if model is User and key == "password":
            password = value
            continue
        field = by_column.get(key)
        if field is None:
            raise CommandError(f"{model.__name__} 沒有欄位 {key}")
        kwargs[field.attname] = _shift(value, field, delta)
    obj = model(**kwargs)
    if password is not None:
        obj.set_password(password)
    return obj


class Command(BaseCommand):
    help = "載入示範資料（與前端 mock 相同）"

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true", help="先刪除所有業務資料與使用者再載入")

    @transaction.atomic
    def handle(self, *args, flush=False, **options):
        data = json.loads(FIXTURE.read_text(encoding="utf-8"))
        delta = timedelta(days=(timezone.localdate() - date.fromisoformat(data["reference_date"])).days)

        if flush:
            for _, model in reversed(TABLES):
                model.objects.all().delete()
        elif Tree.objects.exists() or User.objects.filter(email__in=[u["email"] for u in data["users"]]).exists():
            raise CommandError("資料庫已有資料；若要清除後重新載入請加 --flush（會刪除所有使用者與業務資料）。")

        for key, model in TABLES:
            model.objects.bulk_create([_build(model, row, delta) for row in data[key]])
            self.stdout.write(f"  {model._meta.db_table:<22} {len(data[key])} 筆")

        # 明確指定了主鍵，需重設 PostgreSQL 的序列，之後新增的資料才不會撞號
        sql = connection.ops.sequence_reset_sql(no_style(), [model for _, model in TABLES])
        if sql:
            with connection.cursor() as cursor:
                for statement in sql:
                    cursor.execute(statement)

        self.stdout.write(self.style.SUCCESS("示範資料已載入；帳號密碼皆為 demo1234："))
        for user in User.objects.order_by("user_id"):
            self.stdout.write(f"  {user.role:<8} {user.email}")
