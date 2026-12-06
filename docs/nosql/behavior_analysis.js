// MongoDB 行為紀錄（user_events）的分析查詢。
// 執行：docker compose exec -T mongo mongosh -u <MONGO_USER> -p <MONGO_PASSWORD> --quiet < docs/nosql/behavior_analysis.js
// 時間以系統時區（Asia/Taipei）計算。

db = db.getSiblingDB("trees");
const TZ = "Asia/Taipei";

// ------------------------------------------------------------------ 1. 月活躍使用者與成長趨勢
// 每月的事件數、session 數、登入使用者數（MAU）、未登入訪客比例 → 評估系統推廣成效
print("== 1. 每月活躍度 ==");
db.user_events.aggregate([
  { $group: {
      _id: { $dateToString: { format: "%Y-%m", date: "$ts", timezone: TZ } },
      events: { $sum: 1 },
      sessions: { $addToSet: "$session_id" },
      users: { $addToSet: "$user_id" },
      anonymous: { $sum: { $cond: [{ $eq: ["$user_id", null] }, 1, 0] } },
  } },
  { $project: {
      _id: 0, month: "$_id", events: 1,
      sessions: { $size: "$sessions" },
      mau: { $size: { $filter: { input: "$users", cond: { $ne: ["$$this", null] } } } },
      anonymous_pct: { $round: [{ $multiply: [{ $divide: ["$anonymous", "$events"] }, 100] }, 1] },
  } },
  { $sort: { month: 1 } },
]).forEach(printjson);

// ------------------------------------------------------------------ 2. 使用時段與裝置
// 一天中各小時的瀏覽量與手機比例 → 系統維護時段、前端優先支援的裝置
print("== 2. 各時段的瀏覽量與手機比例 ==");
db.user_events.aggregate([
  { $group: {
      _id: { $hour: { date: "$ts", timezone: TZ } },
      events: { $sum: 1 },
      mobile: { $sum: { $cond: [{ $eq: ["$device", "mobile"] }, 1, 0] } },
  } },
  { $project: { _id: 0, hour: "$_id", events: 1,
                mobile_pct: { $round: [{ $multiply: [{ $divide: ["$mobile", "$events"] }, 100] }, 1] } } },
  { $sort: { hour: 1 } },
]).forEach(printjson);

// ------------------------------------------------------------------ 3. 瀏覽 session 的入口與深度
// 以地圖或搜尋進入的 session，平均檢視幾棵樹、跳出率（沒有檢視任何樹）各是多少 → 哪個入口較能引導民眾深入瀏覽
print("== 3. 各入口的平均瀏覽深度與跳出率 ==");
db.user_events.aggregate([
  { $match: { source: "generated" } },   // 即時紀錄（live）的 session 定義不同，另行分析
  { $sort: { session_id: 1, ts: 1 } },
  { $group: {
      _id: "$session_id",
      entry: { $first: "$event" },
      views: { $sum: { $cond: [{ $eq: ["$event", "tree_view"] }, 1, 0] } },
  } },
  { $match: { entry: { $in: ["map_browse", "tree_search"] } } },
  { $group: {
      _id: "$entry",
      sessions: { $sum: 1 },
      avg_views: { $avg: "$views" },
      bounce: { $sum: { $cond: [{ $eq: ["$views", 0] }, 1, 0] } },
  } },
  { $project: { _id: 0, entry: "$_id", sessions: 1, avg_views: { $round: ["$avg_views", 2] },
                bounce_pct: { $round: [{ $multiply: [{ $divide: ["$bounce", "$sessions"] }, 100] }, 1] } } },
], { allowDiskUse: true }).forEach(printjson);

// ------------------------------------------------------------------ 4. 搜尋行為
// 最常用的篩選條件、最常被搜尋的樹種 → 改善搜尋介面與預設篩選
print("== 4a. 篩選條件使用次數 ==");
db.user_events.aggregate([
  { $match: { event: "tree_search" } },
  { $project: { f: { $objectToArray: "$filters" } } },
  { $unwind: "$f" },
  { $group: { _id: "$f.k", n: { $sum: 1 } } },
  { $sort: { n: -1 } },
]).forEach(printjson);

print("== 4b. 最常被搜尋的樹種 ==");
db.user_events.aggregate([
  { $match: { event: "tree_search", "filters.spc_common": { $exists: true, $ne: null } } },
  { $group: { _id: "$filters.spc_common", searches: { $sum: 1 }, avg_results: { $avg: "$result_count" } } },
  { $sort: { searches: -1 } },
  { $limit: 10 },
]).forEach(printjson);

// ------------------------------------------------------------------ 5. 各郵遞區號的關注度（與 PostgreSQL 合併分析）
// 每個郵遞區號近一年的檢視次數與不重複瀏覽人數；輸出到 zipcode_interest 集合，
// 再匯入 PostgreSQL 與認養資料合併（見 docs/nosql/README.md 的跨資料庫分析）
print("== 5. 各郵遞區號的關注度（前 10 名）==");
db.user_events.aggregate([
  { $match: { event: "tree_view", ts: { $gte: new Date(Date.now() - 365 * 864e5) } } },
  { $group: { _id: "$zipcode", views: { $sum: 1 }, viewers: { $addToSet: "$session_id" } } },
  { $project: { _id: 0, zipcode: "$_id", views: 1, viewers: { $size: "$viewers" } } },
  { $out: "zipcode_interest" },
], { allowDiskUse: true });
db.zipcode_interest.find({}, { _id: 0 }).sort({ views: -1 }).limit(10).forEach(printjson);

// ------------------------------------------------------------------ 6. 近 90 天最常被檢視的路樹
// 輸出到 tree_interest 集合，再到 PostgreSQL 篩選出「熱門但尚未被認養」的路樹，作為推廣認養的名單
print("== 6. 近 90 天最常被檢視的路樹（前 10 名）==");
db.user_events.aggregate([
  { $match: { event: "tree_view", ts: { $gte: new Date(Date.now() - 90 * 864e5) } } },
  { $group: { _id: "$tree_id", views: { $sum: 1 }, viewers: { $addToSet: "$session_id" },
              zipcode: { $first: "$zipcode" } } },
  { $project: { _id: 0, tree_id: "$_id", zipcode: 1, views: 1, viewers: { $size: "$viewers" } } },
  { $sort: { views: -1 } },
  { $limit: 1000 },
  { $out: "tree_interest" },
], { allowDiskUse: true });
db.tree_interest.find({}, { _id: 0 }).sort({ views: -1 }).limit(10).forEach(printjson);
