"""產生模擬資料：USERS 等 15 張資料表 + MongoDB 行為紀錄。

前提：ZIPCODE、SPECIES_TRAIT、TREES 已匯入真實資料（本指令只讀取，不會清除）。

    python manage.py generate_data --flush                                 # 不使用 311，全部模擬
    python manage.py generate_data --flush --nyc311 data/nyc311_trees.csv  # 回報與許願使用 311 真實案件
    python manage.py generate_data --flush --scale 0.2                     # 小量（展示用）

--flush 會清除 15 張資料表（含所有使用者）與 MongoDB 的 user_events，
並移除先前由許願種植新增的路樹；ZIPCODE、SPECIES_TRAIT 與匯入的 TREES 不受影響。
同一個 --seed 會產生相同的資料。所有帳號的密碼皆為 demo1234。

產生原則見 docs/data_generation.md。
"""

import os
import shutil
import time
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connection, transaction
from django.utils import timezone

from accounts.models import User, Worker, WorkerArea
from adoptions.models import Adoption, AdoptionApplication, CareLog, LogPhoto, Suspension, Violation
from core import behavior
from core.datagen import nyc311
from core.datagen.behavior import BehaviorGenerator
from core.datagen.simulate import Simulator, TreeData
from tickets.models import Assignment, IssueTicket, MaintResult, ResultPhoto, TicketPhoto
from trees.models import SpeciesTrait, Tree, Zipcode
from wishes.models import WishRequest

PASSWORD = "demo1234"
SAMPLE_PHOTOS = Path(__file__).resolve().parents[2] / "fixtures" / "sample_photos"

# 與 simulate.py 產生的列順序一致
COLUMNS = {
    "users": ["user_id", "name", "email", "role", "account_status", "last_login", "password"],
    "worker": ["user_id", "employment_type", "area_source", "area_set_by", "area_set_at"],
    "worker_area": ["user_id", "zipcode"],
    "adoption_application": ["application_id", "user_id", "tree_id", "applied_at", "status", "reviewed_by",
                             "reviewed_at", "review_note"],
    "suspension": ["suspension_id", "user_id", "reason", "suspended_by", "suspended_at", "lifted_at", "lifted_by",
                   "lift_reason"],
    "adoption": ["application_id", "adopted_at", "released_at", "end_reason", "suspension_id"],
    "care_log": ["log_id", "application_id", "work_date", "content", "note", "submitted_at", "status", "reviewed_by",
                 "reviewed_at", "points_earned"],
    "log_photo": ["log_id", "photo_url"],
    "violation": ["violation_id", "application_id", "ticket_id", "reason", "points_deducted", "recorded_by",
                  "recorded_at"],
    "issue_ticket": ["ticket_id", "tree_id", "ticket_type", "issue_type", "description", "reporter_id", "created_at",
                     "accepted_by", "accepted_at", "status", "resolved_at", "cancelled_by", "cancelled_at",
                     "cancel_reason"],
    "ticket_photo": ["ticket_id", "photo_url"],
    "assignment": ["assignment_id", "ticket_id", "assignee_id", "assigned_by", "assigned_at", "due_date"],
    "maint_result": ["result_id", "assignment_id", "work_date", "content", "note", "submitted_at", "reviewed_at",
                     "status", "reviewed_by", "review_comment"],
    "result_photo": ["result_id", "photo_url"],
    "wish_request": ["wish_id", "requester_id", "wished_species", "worker_id", "new_tree_id", "address", "lat", "lng",
                     "reviewed_by", "reviewed_at", "status", "created_at"],
    "trees": ["tree_id", "spc_common", "zipcode", "address", "latitude", "longitude", "status", "health",
              "root_stone", "trunk_wire", "brch_light", "brch_shoe", "adoption_open", "is_active", "removed_at"],
}

GENERATED_MODELS = [
    User, Worker, WorkerArea, AdoptionApplication, Suspension, Adoption, CareLog, LogPhoto, Violation,
    IssueTicket, TicketPhoto, Assignment, MaintResult, ResultPhoto, WishRequest,
]


class Writer:
    """分批寫入；PostgreSQL 用 COPY，其他資料庫用 executemany。

    外鍵在 PostgreSQL 為 DEFERRABLE INITIALLY DEFERRED，整批在同一個交易內寫入，
    所以寫入順序不必依外鍵相依關係排列。
    """

    def __init__(self, extra=None, batch=20000):
        self.buffers = {name: [] for name in COLUMNS}
        self.counts = {name: 0 for name in COLUMNS}
        self.extra = extra or {}
        self.batch = batch

    def add(self, table, row):
        buf = self.buffers[table]
        buf.append(row + self.extra.get(table, []))
        if len(buf) >= self.batch:
            self.flush(table)

    def flush(self, table=None):
        for name in [table] if table else list(self.buffers):
            rows = self.buffers[name]
            if not rows:
                continue
            cols = COLUMNS[name]
            col_sql = ", ".join(connection.ops.quote_name(c) for c in cols)
            with connection.cursor() as cursor:
                if connection.vendor == "postgresql":
                    with cursor.cursor.copy(f"COPY {connection.ops.quote_name(name)} ({col_sql}) FROM STDIN") as copy:
                        for row in rows:
                            copy.write_row(row)
                else:
                    marks = ", ".join(["%s"] * len(cols))
                    cursor.executemany(f"INSERT INTO {connection.ops.quote_name(name)} ({col_sql}) VALUES ({marks})", rows)
            self.counts[name] += len(rows)
            self.buffers[name] = []


class Command(BaseCommand):
    help = "產生 15 張資料表的模擬資料與 MongoDB 行為紀錄（ZIPCODE / SPECIES_TRAIT / TREES 需先匯入）"

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true", help="先清除既有的模擬資料與行為紀錄")
        parser.add_argument("--nyc311", metavar="CSV", help="NYC 311 路樹案件 CSV（fetch_311 下載）")
        parser.add_argument("--start", default="2024-01-01", help="模擬起始日，預設 2024-01-01；結束於現在")
        parser.add_argument("--scale", type=float, default=1.0, help="資料量倍率，預設 1.0")
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--sessions", type=int, default=None,
                            help="背景瀏覽 session 數，預設 150000 × scale")
        parser.add_argument("--skip-behavior", action="store_true", help="不產生 MongoDB 行為紀錄")

    def handle(self, *args, **opts):
        began = time.monotonic()
        if not Tree.objects.exists():
            raise CommandError("TREES 沒有資料，請先匯入路樹、郵遞區號與樹種資料。")
        if User.objects.exists() and not opts["flush"]:
            raise CommandError("資料庫已有使用者資料；如要重新產生請加上 --flush。")
        if opts["scale"] <= 0:
            raise CommandError("--scale 必須大於 0。")

        records = []
        if opts["nyc311"]:
            path = Path(opts["nyc311"])
            if not path.exists():
                raise CommandError(f"找不到 {path}；請先執行 python manage.py fetch_311。")
            records, skipped = nyc311.read_csv(path)
            n_wish = sum(r.kind == "wish" for r in records)
            self.stdout.write(f"讀取 311：回報 {len(records) - n_wish}、種樹許願 {n_wish}（略過 {skipped} 列）")

        mongo = None
        if not opts["skip_behavior"]:
            mongo = behavior.get_collection(timeout_ms=5000)
            if mongo is None:
                self.stdout.write(self.style.WARNING("未設定 MONGO_URL，略過行為紀錄。"))
            else:
                self._check_mongo(mongo)

        tz = timezone.get_current_timezone()
        start_date = date.fromisoformat(opts["start"])
        start = datetime(start_date.year, start_date.month, start_date.day, tzinfo=tz)
        now = timezone.now()
        if start >= now:
            raise CommandError("--start 必須早於今天。")

        with transaction.atomic():
            if opts["flush"]:
                self._flush(mongo)
            trees, zip_borough, species = self._load_reference()
            self.stdout.write(f"路樹 {len(trees)} 棵（使用中 {sum(trees.active)}）、郵遞區號 {len(zip_borough)}、樹種 {len(species)}")
            photo_urls = self._sample_photos()
            writer = Writer(extra={"users": [make_password(PASSWORD)]})
            superuser = None
            if os.environ.get("DJANGO_SUPERUSER_EMAIL") and os.environ.get("DJANGO_SUPERUSER_NAME"):
                superuser = (os.environ["DJANGO_SUPERUSER_EMAIL"], os.environ["DJANGO_SUPERUSER_NAME"])
            sim = Simulator(writer=writer, trees=trees, zip_borough=zip_borough, species=species, start=start,
                            now=now, scale=opts["scale"], seed=opts["seed"], records311=records,
                            photo_urls=photo_urls, log=self.stdout.write, superuser=superuser)
            self.stdout.write(f"模擬期間 {start:%Y-%m-%d} ～ {now.astimezone(tz):%Y-%m-%d}")
            sim.run()
            writer.flush()
            if sim.current_adopted_trees:
                Tree.objects.filter(tree_id__in=sim.current_adopted_trees).update(adoption_open=False)
            self._reset_sequences()

        self.stdout.write("各資料表筆數：")
        for name, n in writer.counts.items():
            self.stdout.write(f"  {name:22s}{n:>10,}")

        if mongo is not None:
            sessions = opts["sessions"] if opts["sessions"] is not None else int(150000 * opts["scale"])
            ensure_start = time.monotonic()
            behavior.ensure_indexes(mongo)
            total = BehaviorGenerator(sim, mongo, sessions, log=self.stdout.write).run()
            self.stdout.write(f"  user_events（MongoDB）{total:>10,}（{time.monotonic() - ensure_start:.0f} 秒）")

        self.stdout.write(self.style.SUCCESS(
            f"完成，共 {time.monotonic() - began:.0f} 秒。示範帳號：admin@example.com / maintain@example.com / "
            f"user@example.com，所有帳號密碼皆為 {PASSWORD}"))

    # ------------------------------------------------------------

    def _check_mongo(self, mongo):
        """在寫入 PostgreSQL 之前先確認 MongoDB 可連線、帳號密碼正確，避免跑到一半才失敗。"""
        from pymongo.errors import OperationFailure, PyMongoError

        try:
            mongo.find_one({}, {"_id": 1})
        except OperationFailure as exc:
            if exc.code == 18:
                raise CommandError(
                    "MongoDB 帳號密碼錯誤（Authentication failed）。\n"
                    "MONGO_USER / MONGO_PASSWORD 只在 mongo 資料卷第一次建立時套用；之後修改 .env 不會改變既有帳號。\n"
                    "行為紀錄可以重新產生，最簡單的作法是刪除 mongo 資料卷後重建（見 README「MongoDB 帳號密碼」），"
                    "或加上 --skip-behavior 只產生關聯式資料庫的資料。"
                ) from exc
            raise CommandError(f"MongoDB 錯誤：{exc}") from exc
        except PyMongoError as exc:
            raise CommandError(f"無法連線 MongoDB：{exc}（可加上 --skip-behavior 略過行為紀錄）") from exc

    def _load_reference(self):
        trees = TreeData()
        rows = Tree.objects.order_by("tree_id").values_list(
            "tree_id", "zipcode_id", "species_id", "status", "health", "latitude", "longitude",
            "trunk_wire", "brch_light", "adoption_open", "is_active", "address",
        )
        for tid, z, sp, st, he, la, lo, tw, bl, op, ac, addr in rows.iterator(chunk_size=20000):
            trees.ids.append(tid)
            trees.zips.append(z)
            trees.species.append(sp)
            trees.status.append(st)
            trees.health.append(he)
            trees.lat.append(float(la))
            trees.lng.append(float(lo))
            trees.wire.append(tw or bl)
            trees.open.append(op)
            trees.active.append(ac)
            trees.address.append(addr)
        zip_borough = dict(Zipcode.objects.values_list("zipcode", "borough"))
        counts = {}
        for sp in trees.species:
            counts[sp] = counts.get(sp, 0) + 1
        species = [(name, wire_ok, counts.get(name, 0))
                   for name, wire_ok in SpeciesTrait.objects.values_list("spc_common", "near_wire_ok")]
        if not species:
            raise CommandError("SPECIES_TRAIT 沒有資料。")
        return trees, zip_borough, species

    def _sample_photos(self):
        """把示意照片複製到 MEDIA_ROOT，所有模擬的照片網址都指向這幾張。"""
        target = Path(settings.MEDIA_ROOT) / "uploads" / "samples"
        target.mkdir(parents=True, exist_ok=True)
        urls = []
        for src in sorted(SAMPLE_PHOTOS.glob("*")):
            shutil.copyfile(src, target / src.name)
            urls.append(f"{settings.MEDIA_URL}uploads/samples/{src.name}")
        return urls

    def _flush(self, mongo):
        planted = list(WishRequest.objects.exclude(new_tree__isnull=True).values_list("new_tree_id", flat=True))
        adopted = list(Adoption.objects.filter(released_at__isnull=True).values_list("application__tree_id", flat=True))
        tables = [m._meta.db_table for m in GENERATED_MODELS] + ["django_admin_log"]
        with connection.cursor() as cursor:
            if connection.vendor == "postgresql":
                # 先讓延遲檢查的外鍵立即檢查完，TRUNCATE 才不會因尚未觸發的檢查而失敗；之後恢復延遲
                cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
                cursor.execute(
                    "TRUNCATE " + ", ".join(connection.ops.quote_name(t) for t in tables) + " RESTART IDENTITY")
                cursor.execute("SET CONSTRAINTS ALL DEFERRED")
            else:
                for t in reversed(tables):
                    cursor.execute(f"DELETE FROM {connection.ops.quote_name(t)}")
        cursor_tables = connection.introspection.table_names()
        if "django_session" in cursor_tables:
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM django_session")
        Tree.objects.filter(tree_id__in=planted).delete()
        Tree.objects.filter(tree_id__in=adopted).update(adoption_open=True)
        if mongo is not None:
            mongo.drop()
        self.stdout.write(f"已清除既有資料（移除許願種植的路樹 {len(planted)} 棵）")

    def _reset_sequences(self):
        sql = connection.ops.sequence_reset_sql(no_style(), GENERATED_MODELS)
        with connection.cursor() as cursor:
            for statement in sql:
                cursor.execute(statement)
