"""NYC 311 路樹相關案件：下載、解析，並對應到系統的問題類型。

資料來源：NYC Open Data「311 Service Requests」（資料集 erm2-nwe9），
只取公園處（DPR）受理的路樹相關案件。欄位名稱同時接受 API 格式（created_date）
與網頁匯出格式（Created Date）。

對應規則：
- New Tree Request                        → 種樹許願（WISH_REQUEST）
- 其餘路樹案件依 complaint_type + descriptor → 問題回報（ISSUE_TICKET.issue_type）
- resolution_description 含「查無問題、不需處理、重複」等字眼 → 管理員不受理
"""

import csv
import re
from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone

DATASET_URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.csv"
FIELDS = [
    "unique_key", "created_date", "closed_date", "complaint_type", "descriptor", "status",
    "resolution_description", "incident_zip", "incident_address", "borough", "latitude", "longitude",
]
DEFAULT_WHERE = (
    "agency = 'DPR' AND (complaint_type like '%Tree%' "
    "OR complaint_type in ('Root/Sewer/Sidewalk Condition', 'Uprooted Stump'))"
)

_REJECT_RE = re.compile(
    r"no (violation|action|work|tree)|not warranted|did not (observe|find)|could not (find|locate)"
    r"|unable to (find|locate)|not (found|located)|duplicate|private property|not a city tree|no further action",
    re.I,
)
_WISH_REJECT_RE = re.compile(r"not suitable|unsuitable|cannot be planted|not feasible|no planting|not possible", re.I)
_WISH_APPROVE_RE = re.compile(r"(will be|was|has been|scheduled .*) planted|planting", re.I)


@dataclass
class Record311:
    kind: str                 # "report" 或 "wish"
    created_at: datetime
    closed_at: datetime | None
    issue_type: str | None
    lat: float
    lng: float
    address: str | None
    reject_hint: bool
    approve_hint: bool


def map_complaint(complaint_type, descriptor):
    """回傳 ("wish", None)、("report", issue_type)；不是路樹案件回傳 None。"""
    ctype = (complaint_type or "").strip().lower()
    desc = (descriptor or "").strip().lower()
    if not ctype:
        return None
    if "new tree" in ctype:
        return "wish", None
    if re.search(r"insect|disease|pest|beetle|fung", desc):
        return "report", "病蟲害"
    if "dead" in ctype or "dying" in ctype:
        return "report", "樹木枯死"
    if "stump" in ctype:   # 須在 root 之前判斷（"uprooted" 含有 "root"）
        return "report", "樹樁殘留"
    if "root" in ctype or "sidewalk" in ctype or "sewer" in ctype:
        return "report", "根部隆起"
    if "illegal" in ctype:
        return "report", "人為破壞"
    if "overgrown" in ctype:
        if re.search(r"sign|light|traffic|signal", desc):
            return "report", "枝條遮蔽號誌"
        if re.search(r"wire|line|cable", desc):
            return "report", "枝條碰觸電線"
        return "report", "枝條過長"
    if "damaged" in ctype:
        if re.search(r"lean|uproot|fallen tree|tree down|whole tree", desc):
            return "report", "樹木傾倒"
        if re.search(r"wire|line|cable", desc):
            return "report", "枝條碰觸電線"
        return "report", "枝條斷裂"
    if "tree" in ctype:
        return "report", "其他"
    return None


_DATE_FORMATS = ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y %I:%M:%S %p", "%Y-%m-%d %H:%M:%S")


def parse_datetime(value):
    """311 的時間沒有時區；一律視為系統時區（settings.TIME_ZONE）的當地時間。"""
    value = (value or "").strip()
    if not value:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return timezone.make_aware(datetime.strptime(value, fmt))
        except ValueError:
            continue
    return None


def _normalize_header(name):
    return name.strip().lower().replace(" ", "_")


def read_csv(path):
    """逐筆產生 Record311；缺座標、缺時間或不是路樹案件的列直接略過。回傳 (records, skipped)。"""
    records, skipped = [], 0
    with open(path, newline="", encoding="utf-8-sig") as fp:
        reader = csv.DictReader(fp)
        reader.fieldnames = [_normalize_header(n) for n in reader.fieldnames or []]
        for row in reader:
            mapped = map_complaint(row.get("complaint_type"), row.get("descriptor"))
            created = parse_datetime(row.get("created_date"))
            try:
                lat, lng = float(row.get("latitude") or ""), float(row.get("longitude") or "")
            except ValueError:
                lat = lng = None
            if mapped is None or created is None or lat is None or not lat or not lng:
                skipped += 1
                continue
            closed = parse_datetime(row.get("closed_date"))
            resolution = row.get("resolution_description") or ""
            kind, issue = mapped
            if kind == "wish":
                reject_hint = bool(_WISH_REJECT_RE.search(resolution))
                approve_hint = not reject_hint and bool(_WISH_APPROVE_RE.search(resolution))
            else:
                reject_hint, approve_hint = bool(_REJECT_RE.search(resolution)), False
            address = (row.get("incident_address") or "").strip().upper() or None
            records.append(Record311(kind, created, closed, issue, lat, lng, address, reject_hint, approve_hint))
    records.sort(key=lambda r: r.created_at)
    return records, skipped
