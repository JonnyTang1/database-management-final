"""下載 NYC 311 路樹相關案件，存成 CSV 供 generate_data --nyc311 使用。

    python manage.py fetch_311                                  # 2024-01-01 至今，存到 data/nyc311_trees.csv
    python manage.py fetch_311 --start 2025-01-01 --end 2025-12-31 --out data/311_2025.csv

需要能連到 data.cityofnewyork.us。匿名存取有頻率限制；若被限制，可在 .env 設定
SOCRATA_APP_TOKEN（到 NYC Open Data 免費申請）。
"""

import csv
import io
import os
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.datagen.nyc311 import DATASET_URL, DEFAULT_WHERE, FIELDS

PAGE = 50000


class Command(BaseCommand):
    help = "下載 NYC 311 路樹相關案件（CSV）"

    def add_arguments(self, parser):
        parser.add_argument("--start", default="2024-01-01", help="起始日期（含），預設 2024-01-01")
        parser.add_argument("--end", default=None, help="結束日期（含），預設今天")
        parser.add_argument("--out", default=str(Path(settings.BASE_DIR) / "data" / "nyc311_trees.csv"))
        parser.add_argument("--where", default=DEFAULT_WHERE, help="額外的 SoQL 篩選條件")

    def handle(self, *args, **opts):
        start = date.fromisoformat(opts["start"])
        end = date.fromisoformat(opts["end"]) if opts["end"] else date.today()
        where = f"created_date between '{start}T00:00:00' and '{end}T23:59:59' AND ({opts['where']})"
        out = Path(opts["out"])
        out.parent.mkdir(parents=True, exist_ok=True)
        headers = {"User-Agent": "street-tree-course-project"}
        if os.environ.get("SOCRATA_APP_TOKEN"):
            headers["X-App-Token"] = os.environ["SOCRATA_APP_TOKEN"]

        total, offset = 0, 0
        with open(out, "w", encoding="utf-8", newline="") as fp:
            while True:
                query = urllib.parse.urlencode({
                    "$select": ",".join(FIELDS), "$where": where, "$order": "unique_key",
                    "$limit": PAGE, "$offset": offset,
                })
                body = self._get(f"{DATASET_URL}?{query}", headers)
                # 欄位內可能含換行，以 csv 模組解析才能正確計算筆數
                rows = list(csv.reader(io.StringIO(body)))
                if offset == 0:
                    if not rows:
                        break
                    writer = csv.writer(fp)
                    writer.writerow(rows[0])
                rows = rows[1:]
                writer.writerows(rows)
                total += len(rows)
                self.stdout.write(f"  已下載 {total} 筆")
                if len(rows) < PAGE:
                    break
                offset += PAGE
        if total == 0:
            raise CommandError("沒有下載到任何資料，請確認日期範圍與 --where 條件。")
        self.stdout.write(self.style.SUCCESS(f"完成：{total} 筆，存於 {out}"))

    def _get(self, url, headers, retries=4):
        for attempt in range(retries):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as resp:
                    return resp.read().decode("utf-8")
            except OSError as exc:
                if attempt == retries - 1:
                    raise CommandError(f"下載失敗：{exc}") from exc
                time.sleep(2 ** attempt * 3)
        return ""
