"""產生 MongoDB 的使用者行為紀錄（user_events）。

兩種來源：
1. 與關聯式資料庫一致的行為：回報前檢視該路樹、申請認養前搜尋並檢視、
   提交日誌前檢視自己的樹、許願前瀏覽地圖。
2. 背景瀏覽：一般使用者與未登入訪客的瀏覽 session。每個 session 有 1–8 個事件，
   郵遞區號的熱門程度 = 路樹數 × 該區的關注度係數（對數常態），
   每日數量隨系統成長、週末與春夏較多，一天中的分布與民眾作息相同。
"""

import math
import uuid
from collections import Counter, defaultdict
from datetime import timedelta

from .simulate import CITIZEN_HOURS, WeightedPicker

BATCH = 5000


class BehaviorGenerator:
    def __init__(self, sim, collection, sessions, log=print):
        self.sim, self.col, self.n_sessions, self.log = sim, collection, sessions, log
        self.rng = sim.rng
        self.t = sim.t
        self.buf, self.count = [], Counter()
        t = self.t
        self.zip_trees = defaultdict(list)
        for i in sim.active_idx:
            self.zip_trees[t.zips[i]].append(i)
        self.species_count = Counter(t.species[i] for i in sim.active_idx)
        self.borough_count = Counter(sim.zip_borough.get(t.zips[i]) for i in sim.active_idx)
        zips = sorted(self.zip_trees)
        interest = {z: math.exp(self.rng.gauss(0, 0.8)) for z in zips}
        self.zip_picker = WeightedPicker(zips, [len(self.zip_trees[z]) * interest[z] for z in zips])
        self.streets = [a.split(" ", 1)[1] for a in (t.address[i] for i in sim.active_idx[:: max(1, len(sim.active_idx) // 3000)])
                        if a and " " in a]

    # ------------------------------------------------------------ 輸出

    def emit(self, doc):
        doc["source"] = "generated"
        self.buf.append(doc)
        self.count[doc["event"]] += 1
        if len(self.buf) >= BATCH:
            self.flush()

    def flush(self):
        if self.buf:
            self.col.insert_many(self.buf, ordered=False)
            self.buf = []

    def base(self, ts, session, user_id, device):
        return {"ts": ts, "session_id": session, "user_id": user_id,
                "role": "general" if user_id else None, "device": device}

    def device(self):
        return "mobile" if self.rng.random() < 0.62 else "desktop"

    # ------------------------------------------------------------ 事件

    def view(self, ts, session, user_id, device, idx):
        t = self.t
        doc = self.base(ts, session, user_id, device)
        doc.update(event="tree_view", tree_id=t.ids[idx], zipcode=t.zips[idx],
                   borough=self.sim.zip_borough.get(t.zips[idx]), spc_common=t.species[idx])
        self.emit(doc)

    def search(self, ts, session, user_id, device, zipcode, adoptable=None):
        rng, t = self.rng, self.t
        filters, kind = {}, rng.random()
        if adoptable:
            filters = {"zipcode": zipcode, "adoptable": True}
            n = int(len(self.zip_trees[zipcode]) * 0.85)
        elif kind < 0.35:
            filters, n = {"zipcode": zipcode}, len(self.zip_trees[zipcode])
        elif kind < 0.55:
            b = self.sim.zip_borough.get(zipcode)
            filters, n = {"borough": b}, self.borough_count[b]
        elif kind < 0.75:
            sp = t.species[rng.choice(self.zip_trees[zipcode])]
            filters, n = {"spc_common": sp, "zipcode": zipcode}, max(1, int(len(self.zip_trees[zipcode]) * self.species_count[sp] / max(len(self.sim.active_idx), 1)))
        elif kind < 0.9 and self.streets:
            filters, n = {"search": rng.choice(self.streets)}, rng.randint(0, 400)
        else:
            filters, n = {"zipcode": zipcode, "health": "Poor"}, int(len(self.zip_trees[zipcode]) * 0.06)
        doc = self.base(ts, session, user_id, device)
        doc.update(event="tree_search", filters=filters, result_count=n, zipcode=filters.get("zipcode"))
        self.emit(doc)

    def browse(self, ts, session, user_id, device, la, lo, zipcode):
        rng = self.rng
        zoom = rng.choices([14, 15, 16, 17, 18], [10, 25, 35, 20, 10])[0]
        half = 0.02 / 2 ** (zoom - 14)
        n = int(len(self.zip_trees.get(zipcode, ())) * min(1.0, (half / 0.01) ** 2)) if zipcode else 0
        doc = self.base(ts, session, user_id, device)
        doc.update(event="map_browse", bbox=[round(la - half, 6), round(lo - half * 1.3, 6),
                                             round(la + half, 6), round(lo + half * 1.3, 6)],
                   zoom=zoom, result_count=min(n, 1000), truncated=n > 1000, zipcode=zipcode)
        self.emit(doc)

    # ------------------------------------------------------------ 產生

    def run(self):
        self.related()
        self.background()
        self.flush()
        self.log("  行為紀錄：" + "、".join(f"{k} {v}" for k, v in sorted(self.count.items())))
        return sum(self.count.values())

    def related(self):
        rng, t, act = self.rng, self.t, self.sim.activity
        for uid, idx, created in act["reports"]:
            if rng.random() < 0.7:
                s, dev = uuid.uuid4().hex, self.device()
                ts = created - timedelta(minutes=rng.uniform(1, 30))
                if rng.random() < 0.3:
                    self.browse(ts - timedelta(minutes=rng.uniform(1, 5)), s, uid, dev, t.lat[idx], t.lng[idx], t.zips[idx])
                self.view(ts, s, uid, dev, idx)
        for uid, idx, applied in act["applications"]:
            s, dev = uuid.uuid4().hex, self.device()
            first = applied - timedelta(days=rng.uniform(0, 7))
            if rng.random() < 0.5:
                self.search(first - timedelta(minutes=2), s, uid, dev, t.zips[idx], adoptable=True)
            for k in range(rng.randint(1, 4)):
                ts = first + (applied - first) * (k / 4) if k else first
                self.view(ts, s if k == 0 else uuid.uuid4().hex, uid, dev, idx)
        for uid, idx, submitted in act["care_logs"]:
            if rng.random() < 0.4:
                self.view(submitted - timedelta(minutes=rng.uniform(1, 20)), uuid.uuid4().hex, uid, self.device(), idx)
        for uid, la, lo, created, zipcode in act["wishes"]:
            if zipcode and rng.random() < 0.8:
                self.browse(created - timedelta(minutes=rng.uniform(1, 15)), uuid.uuid4().hex, uid, self.device(), la, lo, zipcode)

    def background(self):
        rng, sim, t = self.rng, self.sim, self.t
        users = WeightedPicker(sim.generals, [sim.people[u].browse_w for u in sim.generals])
        total_days = max((sim.now - sim.start).days, 1)
        days, weights = [], []
        for k in range(total_days + 1):
            d = (sim.start + timedelta(days=k)).astimezone(sim.tz).date()
            growth = 1 + 1.5 * k / total_days
            season = 1.3 if d.month in (4, 5, 6, 7, 8) else 0.8 if d.month in (12, 1, 2) else 1.0
            weekend = 1.25 if d.weekday() >= 5 else 1.0
            days.append(d)
            weights.append(growth * season * weekend)
        day_picker = WeightedPicker(days, weights)

        for d in day_picker.sample(rng, self.n_sessions):
            start = sim.at(d, CITIZEN_HOURS)
            if start > sim.now:
                continue
            user_id = users.pick(rng) if rng.random() < 0.55 else None
            if user_id and rng.random() < 0.6:
                zipcode = sim.people[user_id].zip
            else:
                zipcode = self.zip_picker.pick(rng)
            if zipcode not in self.zip_trees:
                continue
            s, dev, ts = uuid.uuid4().hex, self.device(), start
            entry = rng.random()
            if entry < 0.45:
                anchor = rng.choice(self.zip_trees[zipcode])
                self.browse(ts, s, user_id, dev, t.lat[anchor], t.lng[anchor], zipcode)
            elif entry < 0.8:
                self.search(ts, s, user_id, dev, zipcode)
            for _ in range(rng.choices([0, 1, 2, 3, 5, 7], [15, 35, 22, 13, 10, 5])[0]):
                ts += timedelta(seconds=rng.uniform(10, 240))
                self.view(ts, s, user_id, dev, rng.choice(self.zip_trees[zipcode]))
