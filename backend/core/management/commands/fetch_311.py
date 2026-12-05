"""下載 NYC 311 路樹相關案件，存成 CSV 供 generate_data --nyc311 使用。

    python manage.py fetch_311                                  # 2024-01-01 至今，存到 data/nyc311_trees.csv
    python manage.py fetch_311 --start 2025-01-01 --end 2025-12-31 --out data/311_2025.csv

逐月下載，每個月完成後先存到 data/nyc311_parts/；中途失敗時重新執行同一個指令，
已完成的月份會直接沿用（--refresh 可強制重新下載），不會重複。全部完成後才合併寫入輸出檔，
並依 unique_key 去除重複。

需要能連到 data.cityofnewyork.us。匿名存取有頻率限制；若被限制或常逾時，可在 .env 設定
SOCRATA_APP_TOKEN（到 NYC Open Data 免費申請）。
"""

import csv
import io
import os
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.datagen.nyc311 import DATASET_URL, DEFAULT_WHERE, FIELDS

PAGE = 20000
TIMEOUT = 300


def months(start, end):
    """切成 [月初, 月底]（頭尾以 start / end 為界）。"""
    d = start
    while d <= end:
        nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        yield d, min(end, nxt - timedelta(days=1))
        d = nxt


class Command(BaseCommand):
    help = "下載 NYC 311 路樹相關案件（CSV）"

    def add_arguments(self, parser):
        parser.add_argument("--start", default="2024-01-01", help="起始日期（含），預設 2024-01-01")
        parser.add_argument("--end", default=None, help="結束日期（含），預設今天")
        parser.add_argument("--out", default=str(Path(settings.BASE_DIR) / "data" / "nyc311_trees.csv"))
        parser.add_argument("--where", default=DEFAULT_WHERE, help="額外的 SoQL 篩選條件")
        parser.add_argument("--refresh", action="store_true", help="忽略已下載的月份，全部重新下載")

    def handle(self, *args, **opts):
        start = date.fromisoformat(opts["start"])
        end = date.fromisoformat(opts["end"]) if opts["end"] else date.today()
        out = Path(opts["out"])
        parts = out.parent / f"{out.stem}_parts"
        parts.mkdir(parents=True, exist_ok=True)
        headers = {"User-Agent": "street-tree-course-project"}
        if os.environ.get("SOCRATA_APP_TOKEN"):
            headers["X-App-Token"] = os.environ["SOCRATA_APP_TOKEN"]

        files = []
        for first, last in months(start, end):
            part = parts / f"{first:%Y-%m}_{first:%d}-{last:%d}.csv"
            files.append(part)
            # 本月（資料還會增加）一律重新下載；其他月份已完成就沿用
            if part.exists() and not opts["refresh"] and last < date.today():
                self.stdout.write(f"  {first:%Y-%m} 已下載，略過")
                continue
            where = f"created_date between '{first}T00:00:00' and '{last}T23:59:59' AND ({opts['where']})"
            n = self._download(where, part, headers)
            self.stdout.write(f"  {first:%Y-%m}：{n} 筆")

        total, seen = 0, set()
        tmp = out.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8", newline="") as fp:
            writer = csv.writer(fp)
            header = None
            for part in files:
                with open(part, encoding="utf-8", newline="") as src:
                    reader = csv.reader(src)
                    part_header = next(reader, None)
                    if part_header is None:
                        continue
                    if header is None:
                        header = part_header
                        writer.writerow(header)
                    key = header.index("unique_key") if "unique_key" in header else None
                    for row in reader:
                        if key is not None:
                            if row[key] in seen:
                                continue
                            seen.add(row[key])
                        writer.writerow(row)
                        total += 1
        if total == 0:
            tmp.unlink()
            raise CommandError("沒有下載到任何資料，請確認日期範圍與 --where 條件。")
        tmp.replace(out)
        self.stdout.write(self.style.SUCCESS(f"完成：{total} 筆，存於 {out}"))

    def _download(self, where, part, headers):
        """下載一個月的資料；完整下載後才寫入 part，失敗時不留下不完整的檔案。"""
        all_rows, header, offset = [], None, 0
        while True:
            query = urllib.parse.urlencode({
                "$select": ",".join(FIELDS), "$where": where, "$order": "unique_key",
                "$limit": PAGE, "$offset": offset,
            })
            # 欄位內可能含換行，以 csv 模組解析才能正確計算筆數
            rows = list(csv.reader(io.StringIO(self._get(f"{DATASET_URL}?{query}", headers))))
            if not rows:
                break
            header = header or rows[0]
            all_rows += rows[1:]
            if len(rows) - 1 < PAGE:
                break
            offset += PAGE
        tmp = part.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8", newline="") as fp:
            writer = csv.writer(fp)
            writer.writerow(header or FIELDS)
            writer.writerows(all_rows)
        tmp.replace(part)
        return len(all_rows)

    def _get(self, url, headers, retries=6):
        for attempt in range(retries):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as resp:
                    return resp.read().decode("utf-8")
            except OSError as exc:
                if attempt == retries - 1:
                    raise CommandError(
                        f"下載失敗：{exc}。已完成的月份已保存，直接重新執行同一個指令即可從中斷處繼續。") from exc
                wait = min(2 ** attempt * 5, 120)
                self.stdout.write(f"  連線失敗（{exc}），{wait} 秒後重試……")
                time.sleep(wait)
        return ""
