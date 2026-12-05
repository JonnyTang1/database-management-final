"""以時間軸模擬系統的使用情形，產生 15 張資料表的資料。

已有的真實資料（ZIPCODE、SPECIES_TRAIT、TREES）只讀取，不修改；唯一的例外是
（1）認養中的路樹 adoption_open 改為 false，（2）許願種植完成時新增路樹，
這兩者都與系統實際運作時的行為相同（見 adoptions/services.py、wishes/services.py）。

模擬分成四個階段，每個階段內依時間先後處理事件，讓狀態機與 CHECK 限制自然成立：
1. 使用者：一般使用者、維護人員（含服務範圍）、管理員
2. 認養：申請 → 審核 → 認養 → 維護日誌 → 違規 → 停權 / 復權 / 自願結束
3. 案件：311 真實回報 + 模擬補充回報 + 定期維護 → 受理 → 分派 → 維護結果 → 補件 → 結案
4. 種樹許願：311 New Tree Request（或模擬）→ 審核 → 指定人員 → 種植（新增路樹）

產生的列以 Writer 分批寫入（PostgreSQL 用 COPY），不會一次全部放在記憶體裡。
"""

import bisect
import heapq
import math
import random
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from django.utils import timezone

from . import texts

DAY = timedelta(days=1)
HOUR = timedelta(hours=1)

# 一般民眾一天中各小時的活動比例（0–23 時）
CITIZEN_HOURS = [1, .5, .3, .2, .2, .4, 1, 2.5, 4, 5, 5, 4.5, 4.5, 4.5, 4, 4, 4.5, 5, 5.5, 6, 5.5, 4.5, 3, 2]

# 各行政區的施工效率係數（>1 較慢）：交通、轄區面積與人力負荷的差異
BOROUGH_FACTOR = {"Manhattan": 0.9, "Brooklyn": 1.0, "Queens": 1.15, "Bronx": 1.2, "Staten Island": 0.85}

# 認養人的照護習慣：(比例, 日誌平均間隔天數)
STEWARD_TYPES = {"diligent": (0.35, 10), "regular": (0.45, 24), "lapsing": (0.20, 20)}

DEG_LAT_M = 111_320.0

# 沒有 311 資料時，各問題類型每棵樹每天被回報的機率（依 NYC 311 各類型的大致比例）
SYNTHETIC_REPORT_RATES = {
    "枝條斷裂": 4.0e-5, "枝條過長": 3.2e-5, "樹木枯死": 1.6e-5, "根部隆起": 1.4e-5, "樹木傾倒": 0.6e-5,
    "枝條遮蔽號誌": 0.6e-5, "枝條碰觸電線": 0.5e-5, "人為破壞": 0.4e-5, "樹樁殘留": 0.3e-5, "其他": 0.4e-5,
}
# 311 沒有、但本系統有的問題類型，一律以模擬補充
SUPPLEMENT_REPORT_RATES = {"樹穴環境髒亂": 0.9e-5, "病蟲害": 0.5e-5}
MINOR_ISSUES = {"樹穴環境髒亂", "病蟲害", "枝條過長", "其他"}  # 可交由認養人處理的小問題


# ================================================================ 工具


@dataclass
class TreeData:
    """已在資料庫中的路樹（以陣列存放，index 即為內部編號）。"""

    ids: list = field(default_factory=list)
    zips: list = field(default_factory=list)
    species: list = field(default_factory=list)
    status: list = field(default_factory=list)
    health: list = field(default_factory=list)
    lat: list = field(default_factory=list)
    lng: list = field(default_factory=list)
    wire: list = field(default_factory=list)      # trunk_wire or brch_light
    open: list = field(default_factory=list)      # adoption_open
    active: list = field(default_factory=list)
    address: list = field(default_factory=list)

    def __len__(self):
        return len(self.ids)


class Grid:
    """以約 55 公尺的方格做空間索引，用來找最近的路樹與某半徑內的路樹。"""

    def __init__(self, lat, lng, indexes, cell=0.0005):
        self.lat, self.lng, self.cell = lat, lng, cell
        mean_lat = sum(lat[i] for i in indexes) / max(len(indexes), 1) if indexes else 40.7
        self.m_per_lng = DEG_LAT_M * math.cos(math.radians(mean_lat))
        self.cell_lng = cell * DEG_LAT_M / self.m_per_lng
        self.cells = defaultdict(list)
        for i in indexes:
            self.cells[self._key(lat[i], lng[i])].append(i)

    def _key(self, la, lo):
        return int(math.floor(la / self.cell)), int(math.floor(lo / self.cell_lng))

    def dist_m(self, i, la, lo):
        dy = (self.lat[i] - la) * DEG_LAT_M
        dx = (self.lng[i] - lo) * self.m_per_lng
        return math.hypot(dx, dy)

    def within(self, la, lo, radius_m):
        ky, kx = self._key(la, lo)
        r = int(radius_m / (self.cell * DEG_LAT_M)) + 1
        out = []
        for y in range(ky - r, ky + r + 1):
            for x in range(kx - r, kx + r + 1):
                for i in self.cells.get((y, x), ()):
                    if self.dist_m(i, la, lo) <= radius_m:
                        out.append(i)
        return out

    def nearest(self, la, lo, max_m):
        ky, kx = self._key(la, lo)
        best, best_d = None, max_m
        rings = int(max_m / (self.cell * DEG_LAT_M)) + 1
        for ring in range(rings + 1):
            for y in range(ky - ring, ky + ring + 1):
                for x in range(kx - ring, kx + ring + 1):
                    if max(abs(y - ky), abs(x - kx)) != ring:
                        continue
                    for i in self.cells.get((y, x), ()):
                        d = self.dist_m(i, la, lo)
                        if d <= best_d:
                            best, best_d = i, d
            # 已找到且下一圈的最近距離一定更遠時即可停止
            if best is not None and best_d <= ring * self.cell * DEG_LAT_M:
                break
        return best, best_d


class WeightedPicker:
    def __init__(self, items, weights):
        self.items = list(items)
        total, self.cum = 0.0, []
        for w in weights:
            total += w
            self.cum.append(total)

    def pick(self, rng):
        if not self.items:
            return None
        return self.items[bisect.bisect_left(self.cum, rng.random() * self.cum[-1])]

    def sample(self, rng, k):
        return rng.choices(self.items, cum_weights=self.cum, k=k) if self.items else []


@dataclass
class Person:
    user_id: int
    role: str
    home: int | None = None          # 一般使用者住家附近的路樹（內部編號）
    zip: str | None = None
    report_w: float = 1.0
    browse_w: float = 1.0
    steward: str | None = None       # diligent / regular / lapsing / None
    last_active: datetime | None = None


@dataclass
class WorkerInfo:
    user_id: int
    borough: str
    speed: float
    need_more_p: float
    busy: list = field(default_factory=list)   # 進行中工作的預計完成時間（heap）

    def load(self, t):
        while self.busy and self.busy[0] <= t:
            heapq.heappop(self.busy)
        return len(self.busy)


# ================================================================ 模擬器


class Simulator:
    def __init__(self, *, writer, trees, zip_borough, species, start, now, scale, seed, records311,
                 photo_urls, log=print, superuser=None):
        self.w = writer
        self.t = trees
        self.zip_borough = zip_borough
        self.species = species            # [(spc_common, near_wire_ok, tree_count)]
        self.start, self.now = start, now
        self.scale = scale
        self.rng = random.Random(seed)
        self.seed = seed
        self.records311 = records311 or []
        self.photo_urls = photo_urls
        self.log = log
        self.superuser = superuser
        self.tz = timezone.get_current_timezone()

        active = [i for i in range(len(trees)) if trees.active[i]]
        self.active_idx = active
        self.grid = Grid(trees.lat, trees.lng, active)
        self.alive_idx = [i for i in active if trees.status[i] == "Alive"]

        self.people = {}            # user_id -> Person
        self.admins, self.generals = [], []
        self.workers = {}           # user_id -> WorkerInfo
        self.workers_by_zip = defaultdict(list)
        self.zip_people = {}        # zipcode -> WeightedPicker（回報人）
        self.tree_adoptions = defaultdict(list)   # idx -> [(start, end|None, user_id, application_id)]
        self.next_id = defaultdict(int)
        self.max_tree_id = max(trees.ids) if len(trees) else 0
        # 供行為紀錄（MongoDB）使用的事件摘要
        self.activity = {"reports": [], "applications": [], "care_logs": [], "wishes": []}
        self.current_adopted_trees = set()

    # ------------------------------------------------------------ 共用

    def new_id(self, table):
        self.next_id[table] += 1
        return self.next_id[table]

    def at(self, d, weights=CITIZEN_HOURS):
        h = self.rng.choices(range(24), weights)[0]
        return datetime(d.year, d.month, d.day, h, self.rng.randrange(60), self.rng.randrange(60), tzinfo=self.tz)

    def rand_between(self, a, b):
        return a + (b - a) * self.rng.random()

    def delay(self, median_hours, sigma=0.8):
        return timedelta(hours=median_hours * math.exp(self.rng.gauss(0, sigma)))

    def work_time(self, dt):
        """管理員只在上班時間（週一至週五 9–18 時）處理；非上班時間順延到下個上班日早上。"""
        local = dt.astimezone(self.tz)
        if local.weekday() < 5 and 9 <= local.hour < 18:
            return dt
        d = local.date()
        if local.hour >= 18 or local.weekday() >= 5:
            d += DAY
        while d.weekday() >= 5:
            d += DAY
        return datetime(d.year, d.month, d.day, 9, tzinfo=self.tz) + timedelta(minutes=self.rng.randrange(0, 240))

    def admin(self):
        return self.admin_picker.pick(self.rng)

    def photos(self, p_any, k_max):
        if self.rng.random() >= p_any:
            return []
        return self.rng.sample(self.photo_urls, self.rng.randint(1, min(k_max, len(self.photo_urls))))

    def touch(self, user_id, when):
        p = self.people.get(user_id)
        if p is not None and (p.last_active is None or when > p.last_active):
            p.last_active = when

    def adopter_at(self, idx, when):
        for start, end, user_id, app_id in self.tree_adoptions.get(idx, ()):
            if start <= when and (end is None or when < end):
                return user_id, app_id
        return None

    def run(self):
        self.build_users()
        self.simulate_adoptions()
        self.simulate_tickets()
        self.simulate_wishes()
        self.finish_users()

    # ------------------------------------------------------------ 1. 使用者

    def build_users(self):
        from faker import Faker

        rng, t = self.rng, self.t
        fake_zh, fake_en = Faker("zh_TW"), Faker("en_US")
        fake_zh.seed_instance(self.seed)
        fake_en.seed_instance(self.seed)
        used_emails = set()
        self.user_rows = {}
        boroughs = sorted({b for b in self.zip_borough.values()})

        def email_for(prefix=None):
            while True:
                e = prefix or f"{fake_en.user_name()}{rng.randint(1, 999)}@example.com"
                prefix = None
                if e not in used_emails:
                    used_emails.add(e)
                    return e

        def add_user(role, email=None, name=None, status="active"):
            uid = self.new_id("users")
            self.user_rows[uid] = [uid, name or fake_zh.name(), email_for(email), role, status, None]
            self.people[uid] = Person(uid, role)
            return uid

        # 管理員（第一位為示範帳號）
        self.admins.append(add_user("admin", "admin@example.com", "吳承翰"))
        if self.superuser and self.superuser[0] not in used_emails:
            self.admins.append(add_user("admin", self.superuser[0], self.superuser[1]))
        for _ in range(7):
            self.admins.append(add_user("admin"))
        self.admin_picker = WeightedPicker(self.admins, [rng.uniform(0.5, 2) for _ in self.admins])

        # 維護人員：依各行政區的郵遞區號數與路樹數配置（約每 8,000 棵樹一人），每個郵遞區號由兩位人員負責
        zips_by_borough = defaultdict(list)
        for z, b in sorted(self.zip_borough.items()):
            zips_by_borough[b].append(z)
        trees_by_borough = defaultdict(int)
        for i in self.active_idx:
            trees_by_borough[self.zip_borough.get(t.zips[i])] += 1
        first_worker = True
        for b in boroughs:
            zips = zips_by_borough[b]
            n = max(2, round(max(len(zips) / 3.5, trees_by_borough[b] / 8000) * max(self.scale, 0.3)))
            n = min(n, len(zips)) if len(zips) >= 2 else n
            chunks = [zips[k * len(zips) // n:(k + 1) * len(zips) // n] for k in range(n)]
            for k in range(n):
                uid = add_user("worker", "maintain@example.com" if first_worker else None,
                               "林志豪" if first_worker else None)
                first_worker = False
                area = chunks[k] + chunks[(k + 1) % n]
                by_admin = rng.random() < 0.4
                set_at = self.start - timedelta(days=rng.randint(10, 300))
                self.w.add("worker", [uid, "staff" if rng.random() < 0.65 else "contracted",
                                      "admin" if by_admin else "self", self.admin() if by_admin else None, set_at])
                for z in sorted(set(area)):
                    self.w.add("worker_area", [uid, z])
                    self.workers_by_zip[z].append(uid)
                self.workers[uid] = WorkerInfo(uid, b, math.exp(rng.gauss(0, 0.3)), rng.uniform(0.04, 0.2))

        # 一般使用者：住在某棵路樹附近；回報與瀏覽的頻率呈長尾分布
        n_general = max(50, int(20000 * self.scale))
        homes = [rng.choice(self.active_idx) for _ in range(n_general)]
        steward_types = list(STEWARD_TYPES)
        steward_weights = [STEWARD_TYPES[s][0] for s in steward_types]
        for k in range(n_general):
            uid = add_user("general", "user@example.com" if k == 0 else None, "王小明" if k == 0 else None)
            p = self.people[uid]
            p.home, p.zip = homes[k], t.zips[homes[k]]
            p.report_w = min(rng.paretovariate(1.4), 60)
            p.browse_w = min(rng.paretovariate(1.2), 80)
            if k == 0:
                p.steward = "diligent"
            elif rng.random() < 0.12:
                p.steward = rng.choices(steward_types, steward_weights)[0]
            self.generals.append(uid)

        by_zip = defaultdict(list)
        for uid in self.generals:
            by_zip[self.people[uid].zip].append(uid)
        self.zip_people = {z: WeightedPicker(us, [self.people[u].report_w for u in us]) for z, us in by_zip.items()}
        self.all_people = WeightedPicker(self.generals, [self.people[u].report_w for u in self.generals])
        self.log(f"  使用者：管理員 {len(self.admins)}、維護人員 {len(self.workers)}、一般使用者 {len(self.generals)}")

    def reporter_for(self, idx):
        picker = self.zip_people.get(self.t.zips[idx])
        if picker is not None and self.rng.random() < 0.8:
            return picker.pick(self.rng)
        return self.all_people.pick(self.rng)

    # ------------------------------------------------------------ 2. 認養

    def simulate_adoptions(self):
        rng, t = self.rng, self.t
        heap, seq = [], 0
        window = (self.now - self.start).total_seconds()

        def push(when, kind, *payload):
            nonlocal seq
            if when <= self.now:
                seq += 1
                heapq.heappush(heap, (when, seq, kind, payload))

        apps = {}            # application_id -> list（ADOPTION_APPLICATION 一列）
        app_meta = {}        # application_id -> (user_id, idx)
        adoptions = {}       # application_id -> list（ADOPTION 一列）
        ad_meta = {}         # application_id -> dict
        suspensions = {}     # suspension_id -> list
        tree_current = {}    # idx -> application_id
        tree_pending = defaultdict(set)
        user_pending = defaultdict(set)
        user_active = defaultdict(set)
        user_suspended = {}  # user_id -> suspension_id
        user_points = defaultdict(int)

        for uid in self.generals:
            p = self.people[uid]
            if not p.steward:
                continue
            first = self.start + timedelta(seconds=window * math.sqrt(rng.random()))
            if uid == self.generals[0]:
                first = self.start + timedelta(days=rng.randint(5, 30))
            n = rng.choices([1, 2, 3, 4], [70, 20, 7, 3])[0]
            when = first
            for _ in range(n):
                push(self.at(when.date()), "apply", uid)
                when += timedelta(days=rng.expovariate(1 / 90))

        def candidates(p):
            for radius in (300, 800, 2000):
                found = [i for i in self.grid.within(t.lat[p.home], t.lng[p.home], radius)
                         if t.status[i] == "Alive" and t.open[i] and i not in tree_current]
                if found:
                    return found
            return []

        def care_interval(ad, when):
            mean = STEWARD_TYPES[ad["type"]][1]
            month = when.astimezone(self.tz).month
            season = 1.8 if month in (12, 1, 2) else 0.8 if month in (6, 7, 8) else 1.0
            return timedelta(days=mean * season * rng.uniform(0.6, 1.4))

        def end_adoption(app_id, when, reason, suspension_id=None):
            row = adoptions[app_id]
            row[2], row[3], row[4] = when, reason, suspension_id
            user_id, idx = app_meta[app_id]
            user_active[user_id].discard(app_id)
            tree_current.pop(idx, None)
            start, _, u, a = self.tree_adoptions[idx][-1]
            self.tree_adoptions[idx][-1] = (start, when, u, a)

        while heap:
            when, _, kind, payload = heapq.heappop(heap)

            if kind == "apply":
                (uid,) = payload
                if uid in user_suspended:
                    continue
                p = self.people[uid]
                cands = candidates(p)
                if not cands:
                    continue
                pending_near = [i for i in cands if tree_pending.get(i)]
                idx = rng.choice(pending_near) if pending_near and rng.random() < 0.3 else rng.choice(cands)
                if any(app_meta[a][1] == idx for a in user_pending[uid]):
                    continue
                app_id = self.new_id("adoption_application")
                apps[app_id] = [app_id, uid, t.ids[idx], when, "submitted", None, None, None]
                app_meta[app_id] = (uid, idx)
                tree_pending[idx].add(app_id)
                user_pending[uid].add(app_id)
                self.touch(uid, when)
                self.activity["applications"].append((uid, idx, when))
                push(self.work_time(when + self.delay(30)), "review", app_id)

            elif kind == "review":
                (app_id,) = payload
                row = apps[app_id]
                if row[4] != "submitted":
                    continue
                uid, idx = app_meta[app_id]
                tree_pending[idx].discard(app_id)
                user_pending[uid].discard(app_id)
                admin = self.admin()
                row[5], row[6] = admin, when
                if idx in tree_current:
                    row[4], row[7] = "rejected", texts.APPLICATION_REJECT_TAKEN_MANUAL
                    continue
                if uid in user_suspended:
                    row[4], row[7] = "rejected", texts.APPLICATION_REJECT_SUSPENDED_MANUAL
                    continue
                if rng.random() >= 0.86:
                    row[4], row[7] = "rejected", rng.choice(texts.APPLICATION_REJECT_NOTES)
                    continue
                row[4], row[7] = "approved", rng.choice(texts.APPLICATION_APPROVE_NOTES)
                adoptions[app_id] = [app_id, when, None, None, None]
                steward = self.people[uid].steward
                ad = {"type": steward, "last_log": when, "lapses": 0}
                if steward == "lapsing":
                    ad["stop"] = when + timedelta(days=rng.uniform(30, 200))
                elif steward == "regular" and rng.random() < 0.3:
                    ad["stop"] = when + timedelta(days=rng.uniform(200, 700))
                else:
                    ad["stop"] = None
                ad_meta[app_id] = ad
                tree_current[idx] = app_id
                user_active[uid].add(app_id)
                self.tree_adoptions[idx].append((when, None, uid, app_id))
                # 同一棵樹其他審核中的申請自動駁回
                for other in list(tree_pending[idx]):
                    o = apps[other]
                    o[4], o[5], o[6], o[7] = "rejected", admin, when, texts.AUTO_REJECT_TAKEN
                    user_pending[app_meta[other][0]].discard(other)
                tree_pending[idx].clear()
                push(when + care_interval(ad, when), "log", app_id)
                if rng.random() < 0.18:
                    push(when + timedelta(days=rng.uniform(90, 700)), "release", app_id)

            elif kind == "log":
                (app_id,) = payload
                if adoptions[app_id][2] is not None:
                    continue
                ad = ad_meta[app_id]
                uid, idx = app_meta[app_id]
                if ad["stop"] is not None and when >= ad["stop"]:
                    if ad["lapses"] == 0 and rng.random() < 0.3:
                        # 不想繼續照護的人有一部分會主動結束認養，而不是等到被記違規
                        push(when + timedelta(days=rng.uniform(5, 40)), "release", app_id)
                    else:
                        push(max(when, ad["last_log"] + timedelta(days=45)), "lapse", app_id)
                    continue
                submitted = when
                work_date = (submitted - timedelta(hours=rng.choice([0, 0, 0, 12, 30]))).astimezone(self.tz).date()
                adopted_date = adoptions[app_id][1].astimezone(self.tz).date()
                work_date = max(work_date, adopted_date)
                content, points = rng.choice(texts.CARE_LOG_CONTENTS)
                note = rng.choice(texts.CARE_LOG_NOTES) if rng.random() < 0.25 else None
                log_id = self.new_id("care_log")
                reviewed = self.work_time(submitted + self.delay(30))
                if reviewed <= self.now:
                    ok = rng.random() < 0.93
                    row = [log_id, app_id, work_date, content, note, submitted, "approved" if ok else "rejected",
                           self.admin(), reviewed, points if ok else 0]
                else:
                    row = [log_id, app_id, work_date, content, note, submitted, "submitted", None, None, 0]
                self.w.add("care_log", row)
                for url in self.photos(0.75, 3):
                    self.w.add("log_photo", [log_id, url])
                ad["last_log"] = submitted
                self.touch(uid, submitted)
                self.activity["care_logs"].append((uid, idx, submitted))
                push(self.at((when + care_interval(ad, when)).astimezone(self.tz).date()), "log", app_id)

            elif kind == "lapse":
                (app_id,) = payload
                if adoptions[app_id][2] is not None:
                    continue
                ad = ad_meta[app_id]
                if ad["last_log"] + timedelta(days=44) > when:
                    continue
                uid, _ = app_meta[app_id]
                reason, pts = texts.VIOLATION_LAPSE_REASONS[min(ad["lapses"], 2)]
                ad["lapses"] += 1
                recorded = self.work_time(when)
                if recorded > self.now:
                    continue
                self.w.add("violation", [self.new_id("violation"), app_id, None, reason, pts, self.admin(), recorded])
                user_points[uid] += pts
                if user_points[uid] >= 40:
                    push(self.work_time(recorded + timedelta(days=rng.uniform(1, 5))), "suspend", uid)
                elif rng.random() < 0.35:
                    ad["stop"] = recorded + timedelta(days=rng.uniform(60, 200))
                    push(recorded + timedelta(days=rng.uniform(2, 10)), "log", app_id)
                else:
                    push(recorded + timedelta(days=30), "lapse", app_id)

            elif kind == "suspend":
                (uid,) = payload
                if uid in user_suspended or not user_active[uid]:
                    continue
                sid = self.new_id("suspension")
                admin = self.admin()
                suspensions[sid] = [sid, uid, rng.choice(texts.SUSPENSION_REASONS), admin, when, None, None, None]
                user_suspended[uid] = sid
                user_points[uid] = 0
                for app_id in sorted(user_active[uid]):
                    end_adoption(app_id, when, "suspended", sid)
                for app_id in list(user_pending[uid]):
                    a = apps[app_id]
                    a[4], a[5], a[6], a[7] = "rejected", admin, when, texts.AUTO_REJECT_SUSPENDED
                    tree_pending[app_meta[app_id][1]].discard(app_id)
                user_pending[uid].clear()
                if rng.random() < 0.35:
                    push(self.work_time(when + timedelta(days=rng.uniform(60, 240))), "lift", sid)

            elif kind == "lift":
                (sid,) = payload
                row = suspensions[sid]
                row[5], row[6], row[7] = when, self.admin(), rng.choice(texts.LIFT_REASONS)
                user_suspended.pop(row[1], None)
                if rng.random() < 0.4:
                    push(self.at((when + timedelta(days=rng.uniform(14, 90))).date()), "apply", row[1])

            elif kind == "release":
                (app_id,) = payload
                if adoptions[app_id][2] is None:
                    end_adoption(app_id, when, "voluntary")
                    self.touch(app_meta[app_id][0], when)

        for row in apps.values():
            self.w.add("adoption_application", row)
        for row in suspensions.values():
            self.w.add("suspension", row)
        for row in adoptions.values():
            self.w.add("adoption", row)
        self.current_adopted_trees = {t.ids[idx] for idx in tree_current}
        self.log(f"  認養：申請 {len(apps)}、認養 {len(adoptions)}（進行中 {len(tree_current)}）、停權 {len(suspensions)}")

    # ------------------------------------------------------------ 3. 案件

    def _daily_weights(self, issue):
        days, weights = [], []
        d = self.start.astimezone(self.tz).date()
        end = self.now.astimezone(self.tz).date()
        storm = random.Random(self.seed + 7)
        storm_days = {d + timedelta(days=storm.randrange((end - d).days + 1)) for _ in range(6 * ((end - d).days // 365 + 1))}
        while d <= end:
            m = d.month
            w = 1.0
            if issue in ("枝條斷裂", "樹木傾倒"):
                w = (1.6 if m in (6, 7, 8, 9) else 0.8) * (8 if d in storm_days else 1)
            elif issue in ("病蟲害", "樹木枯死"):
                w = 1.8 if m in (5, 6, 7, 8, 9) else 0.5
            elif issue == "枝條過長":
                w = 1.6 if m in (5, 6, 7, 8) else 0.7
            days.append(d)
            weights.append(w * (0.8 if d.weekday() >= 5 else 1.0))
            d += DAY
        return WeightedPicker(days, weights)

    def _synthetic_reports(self, rates):
        t, rng = self.t, self.rng
        weights = []
        for i in self.active_idx:
            w = {"Poor": 4, "Fair": 2, "Good": 1}.get(t.health[i], 1.5)
            if t.status[i] == "Dead":
                w = 3
            weights.append(w * (2 if t.wire[i] else 1))
        tree_picker = WeightedPicker(self.active_idx, weights)
        n_days = max((self.now - self.start).days, 1)
        out = []
        for issue, rate in rates.items():
            n = int(rate * len(self.active_idx) * n_days * self.scale)
            day_picker = self._daily_weights(issue)
            for idx, d in zip(tree_picker.sample(rng, n), day_picker.sample(rng, n)):
                if issue == "樹木枯死" and t.status[idx] == "Alive" and rng.random() < 0.5:
                    continue
                created = self.at(d)
                if created <= self.now:
                    out.append((created, idx, issue, None, None, "synthetic"))
        return out

    def _scheduled_tickets(self):
        """每月由管理員為沒有認養人的路樹排定維護；健康不佳、受電線影響、枯死的樹優先。"""
        t, rng = self.t, self.rng
        by_borough = defaultdict(list)
        for i in self.active_idx:
            by_borough[self.zip_borough.get(t.zips[i], "")].append(i)
        out = []
        month = date(self.start.year, self.start.month, 1)
        end = self.now.astimezone(self.tz).date()
        while month <= end:
            for borough, idxs in by_borough.items():
                quota = int(len(idxs) * 0.03 / 12 * self.scale + rng.random())
                if not quota:
                    continue
                batch_day = month + timedelta(days=rng.randrange(0, 20))
                while batch_day.weekday() >= 5:
                    batch_day += DAY
                created = datetime(batch_day.year, batch_day.month, batch_day.day, 9, tzinfo=self.tz) + timedelta(
                    minutes=rng.randrange(0, 420))
                if created > self.now or created < self.start:
                    continue
                chosen = set()
                for _ in range(quota * 4):
                    if len(chosen) >= quota:
                        break
                    i = rng.choice(idxs)
                    priority = (t.status[i] != "Alive") or t.health[i] == "Poor" or t.wire[i]
                    if (priority or rng.random() < 0.35) and self.adopter_at(i, created) is None:
                        chosen.add(i)
                for i in chosen:
                    if t.status[i] == "Dead":
                        issue = "枯死木移除"
                    elif t.status[i] == "Stump":
                        issue = "樹樁移除"
                    elif t.wire[i]:
                        issue = "電線淨空修剪"
                    elif t.health[i] == "Poor":
                        issue = "健康檢查"
                    else:
                        issue = "定期修剪"
                    out.append((created + timedelta(seconds=rng.randrange(600)), i, issue, None, None, "scheduled"))
            month = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
        return out

    def simulate_tickets(self):
        t, rng = self.t, self.rng
        requests = []
        matched = unmatched = 0
        for r in self.records311:
            if r.kind != "report" or r.created_at < self.start or r.created_at > self.now:
                continue
            if self.scale < 1 and rng.random() > self.scale:
                continue
            idx, _ = self.grid.nearest(r.lat, r.lng, 60)
            if idx is None:
                unmatched += 1
                continue
            matched += 1
            requests.append((r.created_at, idx, r.issue_type, r.reject_hint, r.closed_at, "311"))
        if self.records311:
            self.log(f"  311 回報：對應到路樹 {matched} 筆，60 公尺內找不到路樹而略過 {unmatched} 筆")
            requests += self._synthetic_reports(SUPPLEMENT_REPORT_RATES)
        else:
            requests += self._synthetic_reports({**SYNTHETIC_REPORT_RATES, **SUPPLEMENT_REPORT_RATES})
        requests += self._scheduled_tickets()
        requests.sort(key=lambda r: r[0])

        tree_open = defaultdict(list)   # idx -> [(issue, close_time|None)]
        counts = defaultdict(int)
        for created, idx, issue, hint, closed, source in requests:
            counts[source] += 1
            self._process_ticket(created, idx, issue, hint, closed, source, tree_open)
        self.log("  案件：" + "、".join(f"{k} {v}" for k, v in sorted(counts.items())))

    def _pick_worker(self, idx, when, exclude=None):
        cands = [w for w in self.workers_by_zip.get(self.t.zips[idx], ()) if w != exclude]
        if not cands:
            return None
        a, b = self.rng.choice(cands), self.rng.choice(cands)
        return a if self.workers[a].load(when) <= self.workers[b].load(when) else b

    def _process_ticket(self, created, idx, issue, hint, closed311, source, tree_open):
        t, rng, now = self.t, self.rng, self.now
        ticket_id = self.new_id("issue_ticket")
        scheduled = source == "scheduled"
        adopter = self.adopter_at(idx, created)

        # 回報人：約四分之一匿名；認養中的樹常由認養人自己回報
        reporter = None
        if not scheduled and rng.random() >= 0.25:
            reporter = adopter[0] if adopter and rng.random() < 0.3 else self.reporter_for(idx)
        if reporter:
            self.touch(reporter, created)
            self.activity["reports"].append((reporter, idx, created))

        row = [ticket_id, t.ids[idx], "scheduled" if scheduled else "report", issue,
               None, reporter, created, None, None, "submitted", None, None, None, None]
        if scheduled:
            row[4] = f"{created.year} 年度定期維護排程" if rng.random() < 0.5 else None
            row[7], row[8], row[9] = self.admin(), created, "accepted"
        else:
            row[4] = rng.choice(texts.REPORT_DESCRIPTIONS.get(issue, texts.REPORT_DESCRIPTIONS["其他"]))
            for url in self.photos(0.55, 2):
                self.w.add("ticket_photo", [ticket_id, url])

        open_list = tree_open[idx]
        open_list[:] = [(i, c) for i, c in open_list if c is None or c > created]
        duplicate = any(i == issue for i, _ in open_list)
        close_time = None

        def finish(when):
            nonlocal close_time
            close_time = when

        try:
            if not scheduled:
                review = self.work_time(created + self.delay(20))
                if reporter and rng.random() < 0.02:
                    cancel_at = created + (min(review, now) - created) * rng.random()
                    row[9], row[11], row[12] = "cancelled", reporter, cancel_at
                    row[13] = rng.choice(texts.TICKET_CANCEL_REASONS_REPORTER)
                    return finish(cancel_at)
                if review > now:
                    return
                row[7], row[8] = self.admin(), review
                if (duplicate and rng.random() < 0.85) or hint or rng.random() < 0.05:
                    row[9] = "rejected"
                    return finish(review)
                row[9] = "accepted"
            accepted = row[8]

            # 受理後約 1.5% 被取消（回報人自行處理、併案等）
            cancel_at = None
            if rng.random() < 0.015:
                cancel_at = accepted + timedelta(days=rng.uniform(0.5, 20))
            cutoff = min(now, cancel_at) if cancel_at else now

            self._assign_and_work(ticket_id, idx, issue, accepted, closed311, adopter, cutoff, row)

            if cancel_at and cancel_at <= now and row[10] is None:
                by_reporter = reporter and rng.random() < 0.5
                row[9], row[11], row[12] = "cancelled", reporter if by_reporter else self.admin(), cancel_at
                row[13] = rng.choice(texts.TICKET_CANCEL_REASONS_REPORTER if by_reporter
                                     else texts.TICKET_CANCEL_REASONS_ADMIN)
                return finish(cancel_at)
            if row[10] is not None:
                finish(row[10])

            # 認養中的樹被回報照護不周 → 記錄違規（連結到這筆案件）
            if (not scheduled and adopter and issue in ("樹穴環境髒亂", "樹木枯死") and rng.random() < 0.25):
                when = self.work_time(accepted + timedelta(days=rng.uniform(1, 3)))
                current = self.adopter_at(idx, when)
                if when <= now and current and current[1] == adopter[1]:
                    self.w.add("violation", [self.new_id("violation"), adopter[1], ticket_id,
                                             texts.VIOLATION_TICKET_REASON.format(issue=issue),
                                             rng.choice([5, 10]), self.admin(), when])
        finally:
            self.w.add("issue_ticket", row)
            open_list.append((issue, close_time))

    def _assign_and_work(self, ticket_id, idx, issue, accepted, closed311, adopter, cutoff, ticket_row):
        rng = self.rng
        urgency = texts.URGENCY_DAYS.get(issue, 14)
        assigned_at = self.work_time(accepted + self.delay(6, 0.7))
        if assigned_at > cutoff:
            return
        # 小問題且樹有認養人時，常交由認養人處理（企畫書 1.1.2-5）
        current = self.adopter_at(idx, assigned_at)
        assignee = None
        if current and issue in MINOR_ISSUES and rng.random() < 0.6:
            assignee = current[0]
        if assignee is None:
            assignee = self._pick_worker(idx, assigned_at)
        if assignee is None:
            return

        for attempt in range(2):
            worker = self.workers.get(assignee)
            load = worker.load(assigned_at) if worker else 0
            due = (assigned_at + timedelta(days=urgency * rng.uniform(0.8, 1.3))).astimezone(self.tz).date()
            assignment_id = self.new_id("assignment")
            self.w.add("assignment", [assignment_id, ticket_id, assignee, self.admin(), assigned_at, due])

            if worker is None:      # 認養人
                done = assigned_at + self.delay(72, 0.7)
            else:
                # 手上案件越多越慢，但最多慢一倍（忙不過來時會加派人力，不會無限延後）
                factor = BOROUGH_FACTOR.get(worker.borough, 1.0) * worker.speed * (1 + min(load, 40) / 40)
                done = assigned_at + self.delay(24 * urgency * 0.45 * factor, 0.6)
                if closed311 and closed311 > assigned_at + 4 * HOUR and (closed311 - accepted).days < 400:
                    # 使用 311 真實的結案時間推估完成時間
                    done = max(assigned_at + 2 * HOUR, closed311 - self.delay(14, 0.5))
            due_dt = datetime(due.year, due.month, due.day, 18, tzinfo=self.tz)
            if worker and attempt == 0 and done > due_dt + timedelta(days=7) and rng.random() < 0.35:
                # 逾期太久改派其他人員；原分派不再回報結果
                reassign_at = self.work_time(due_dt + timedelta(days=rng.uniform(1, 4)))
                other = self._pick_worker(idx, reassign_at, exclude=assignee)
                if other and reassign_at <= cutoff:
                    heapq.heappush(worker.busy, reassign_at)
                    assignee, assigned_at = other, reassign_at
                    continue
            break

        if worker:
            heapq.heappush(worker.busy, max(done, assigned_at + HOUR))
        else:
            self.touch(assignee, done)

        need_more_p = worker.need_more_p if worker else 0.15
        submitted = done
        contents = texts.RESULT_CONTENTS.get(issue, texts.RESULT_CONTENTS["其他"])
        for attempt in range(4):
            if submitted > cutoff:
                return
            result_id = self.new_id("maint_result")
            work_date = submitted.astimezone(self.tz).date()
            content = rng.choice(contents)
            note = rng.choice(texts.RESULT_NOTES) if rng.random() < 0.2 else None
            review = self.work_time(submitted + self.delay(20))
            for url in self.photos(0.9, 3):
                self.w.add("result_photo", [result_id, url])
            if review > cutoff:
                self.w.add("maint_result", [result_id, assignment_id, work_date, content, note, submitted,
                                            None, "pending", None, None])
                return
            if attempt < 3 and rng.random() < need_more_p:
                self.w.add("maint_result", [result_id, assignment_id, work_date, content, note, submitted,
                                            review, "need_more", self.admin(), rng.choice(texts.RESULT_NEED_MORE_COMMENTS)])
                submitted = review + self.delay(48, 0.7)
                continue
            self.w.add("maint_result", [result_id, assignment_id, work_date, content, note, submitted,
                                        review, "approved", self.admin(), rng.choice(texts.RESULT_APPROVE_COMMENTS)])
            resolved = self.work_time(review + self.delay(3, 0.5))
            if resolved <= cutoff:
                ticket_row[10] = resolved
            return

    # ------------------------------------------------------------ 4. 種樹許願

    def simulate_wishes(self):
        t, rng = self.t, self.rng
        sp_any = WeightedPicker([s[0] for s in self.species], [max(s[2], 1) ** 0.6 for s in self.species])
        wire_ok = [s for s in self.species if s[1]]
        sp_wire = WeightedPicker([s[0] for s in wire_ok], [max(s[2], 1) ** 0.6 for s in wire_ok])

        sources = []
        for r in self.records311:
            if r.kind == "wish" and self.start <= r.created_at <= self.now:
                if self.scale < 1 and rng.random() > self.scale:
                    continue
                sources.append((r.created_at, r.lat, r.lng, r.address, r.reject_hint, r.approve_hint))
        if not sources:
            # 沒有 311 資料：在既有路樹附近 15–40 公尺處模擬許願地點，春秋兩季較多
            n = int(4000 * self.scale)
            days = self._daily_weights("wish")
            day_list = [d for d in days.items]
            day_picker = WeightedPicker(day_list, [1.8 if d.month in (3, 4, 5, 9, 10) else 1 for d in day_list])
            for d in day_picker.sample(rng, n):
                i = rng.choice(self.active_idx)
                dist, ang = rng.uniform(15, 40), rng.uniform(0, 2 * math.pi)
                la = t.lat[i] + dist * math.sin(ang) / DEG_LAT_M
                lo = t.lng[i] + dist * math.cos(ang) / self.grid.m_per_lng
                created = self.at(d)
                if created <= self.now:
                    sources.append((created, la, lo, t.address[i], False, False))
        sources.sort(key=lambda s: s[0])

        planted = 0
        for created, la, lo, address, reject_hint, approve_hint in sources:
            near, _ = self.grid.nearest(la, lo, 2000)
            zipcode = t.zips[near] if near is not None else None
            requester = self.reporter_for(near) if near is not None else self.all_people.pick(rng)
            species = (sp_wire if wire_ok and rng.random() < 0.35 else sp_any).pick(rng)
            wish_id = self.new_id("wish_request")
            row = [wish_id, requester, species, None, None, (address or "地址未提供")[:150],
                   round(la, 6), round(lo, 6), None, None, "submitted", created]
            self.touch(requester, created)
            self.activity["wishes"].append((requester, la, lo, created, zipcode))
            review = self.work_time(created + self.delay(24 * 7, 0.7))
            if review <= self.now:
                approve = approve_hint or (not reject_hint and rng.random() < 0.55)
                row[8], row[9], row[10] = self.admin(), review, "approved" if approve else "rejected"
                if approve and zipcode:
                    assign_at = self.work_time(review + self.delay(24 * 3, 0.7))
                    worker = self._pick_worker(near, assign_at)
                    if worker and assign_at <= self.now:
                        row[3] = worker
                        plant_at = self._planting_time(assign_at + timedelta(days=14))
                        if plant_at <= self.now and rng.random() < 0.8:
                            row[4] = self._plant(row, near, zipcode, species)
                            row[10] = "planted"
                            planted += 1
            self.w.add("wish_request", row)
        self.log(f"  種樹許願：{len(sources)} 筆，其中種植完成 {planted} 棵（新增至 TREES）")

    def _planting_time(self, earliest):
        """NYC 的植樹季：春季 3/15–5/31、秋季 10/1–11/30。"""
        d = earliest.astimezone(self.tz).date()
        for _ in range(800):
            if (d.month == 3 and d.day >= 15) or d.month in (4, 5, 10, 11):
                break
            d += DAY
        d += timedelta(days=self.rng.randrange(0, 40))
        return datetime(d.year, d.month, d.day, 10, tzinfo=self.tz)

    def _plant(self, wish_row, near, zipcode, species):
        la, lo = wish_row[6], wish_row[7]
        # 座標為 TREES 的候選鍵：與既有路樹重疊時稍微挪動
        while True:
            idx, d = self.grid.nearest(la, lo, 1)
            if idx is None or d > 0.5:
                break
            la, lo = round(la + 0.00001, 6), round(lo + 0.00001, 6)
        self.max_tree_id += 1
        tree_id = self.max_tree_id
        self.w.add("trees", [tree_id, species, zipcode, wish_row[5], la, lo, "Alive", "Good",
                             False, False, False, False, True, True, None])
        return tree_id

    # ------------------------------------------------------------ 收尾

    def finish_users(self):
        """依最後一次活動推算 last_login；長期未使用且沒有進行中業務的少數帳號停用。"""
        rng = self.rng
        cutoff = self.now - timedelta(days=120)
        disabled = 0
        busy_users = {a[2] for adopts in self.tree_adoptions.values() for a in adopts if a[1] is None}
        for uid, p in self.people.items():
            if p.role != "general":
                last = self.now - timedelta(hours=rng.uniform(1, 24 * 10))
            elif p.last_active:
                last = min(self.now, p.last_active + timedelta(minutes=rng.uniform(0, 30)))
            else:
                last = self.start + (self.now - self.start) * rng.random() if rng.random() < 0.7 else None
            status = "active"
            if p.role == "general" and uid not in busy_users and uid != self.generals[0] and (
                    last is None or last < cutoff) and rng.random() < 0.06:
                status, disabled = "disabled", disabled + 1
            row = self.user_rows[uid]
            row[4], row[5] = status, last
            self.w.add("users", row)
        self.log(f"  停用帳號 {disabled} 個")
