"""使用者行為紀錄（MongoDB 集合 user_events）。

為什麼放 NoSQL：行為紀錄是只增不改的大量事件流，不同事件的欄位不一樣
（搜尋有 filters、地圖有 bbox、檢視有 tree_id），也不需要和交易資料做 JOIN
或交易控制；以文件資料庫存放，寫入快、欄位彈性，適合做時間序列與漏斗分析。

文件格式（欄位依事件類型而異）：
    {
      "ts": ISODate,                  # 事件時間（UTC）
      "event": "tree_view" | "tree_search" | "map_browse",
      "session_id": "...", "user_id": 123 | null, "role": "general" | null,
      "device": "mobile" | "desktop",
      "tree_id": 180683, "zipcode": "10025", "borough": "Manhattan", "spc_common": "...",   # tree_view
      "filters": {"zipcode": "10025", "adoptable": true, ...}, "result_count": 42,         # tree_search
      "bbox": [south, west, north, east], "zoom": 16, "truncated": false,                 # map_browse
      "source": "live" | "generated"
    }

未設定 MONGO_URL 或 MongoDB 無法連線時，記錄會被略過，不影響 API 的正常運作。
"""

import hashlib
import logging
import time

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

COLLECTION = "user_events"
_client = None
_down_until = 0.0


def get_collection(timeout_ms=300):
    """回傳 user_events 集合；未設定 MONGO_URL 時回傳 None。"""
    global _client
    url = getattr(settings, "MONGO_URL", "")
    if not url:
        return None
    if _client is None:
        from pymongo import MongoClient

        _client = MongoClient(url, serverSelectionTimeoutMS=timeout_ms, connectTimeoutMS=timeout_ms, tz_aware=True)
    return _client[settings.MONGO_DB][COLLECTION]


def ensure_indexes(collection):
    collection.create_index([("ts", 1)])
    collection.create_index([("event", 1), ("ts", 1)])
    collection.create_index([("tree_id", 1)])
    collection.create_index([("user_id", 1), ("ts", 1)])
    collection.create_index([("zipcode", 1), ("event", 1)])


def _session_id(request):
    key = getattr(getattr(request, "session", None), "session_key", None)
    if not key:
        # 未登入且沒有 session：以 IP + User-Agent 的雜湊識別（不保存原始 IP）
        raw = f"{request.META.get('REMOTE_ADDR', '')}|{request.META.get('HTTP_USER_AGENT', '')}"
        key = "anon-" + hashlib.sha256(raw.encode()).hexdigest()[:16]
    return key


def log_event(request, event, **fields):
    """記錄一筆行為事件；任何錯誤都只寫 log，不會讓 API 失敗。"""
    global _down_until
    if time.monotonic() < _down_until:
        return
    try:
        collection = get_collection()
        if collection is None:
            return
        user = getattr(request, "user", None)
        logged_in = bool(user and user.is_authenticated)
        ua = request.META.get("HTTP_USER_AGENT", "").lower()
        doc = {
            "ts": timezone.now(),
            "event": event,
            "session_id": _session_id(request),
            "user_id": user.pk if logged_in else None,
            "role": user.role if logged_in else None,
            "device": "mobile" if ("mobile" in ua or "android" in ua or "iphone" in ua) else "desktop",
            "source": "live",
            **{k: v for k, v in fields.items() if v not in (None, "", {})},
        }
        collection.insert_one(doc)
    except Exception as exc:  # noqa: BLE001 — 行為紀錄失敗不能影響主要功能
        _down_until = time.monotonic() + 60
        logger.warning("無法寫入行為紀錄（MongoDB）：%s", exc)
