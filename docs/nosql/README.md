# NoSQL 分析：使用者行為紀錄（MongoDB `user_events`）

行為紀錄的欄位與產生方式見 [`docs/data_generation.md`](../data_generation.md) 第 5 節與 `backend/core/behavior.py`。

## 分析項目

查詢都在 [`behavior_analysis.js`](behavior_analysis.js)；第 5、6 項另外與 PostgreSQL 合併
（[`../sql/analysis_interest_vs_adoption.sql`](../sql/analysis_interest_vs_adoption.sql)）。

| # | 分析 | 使用的資料 | 輔助的決策 |
|---|---|---|---|
| 1 | 每月活躍度：事件數、session 數、登入使用者數（MAU）、匿名比例 | MongoDB | 評估推廣成效、預估系統負載成長 |
| 2 | 各時段的瀏覽量與手機比例 | MongoDB | 安排系統維護時段、前端優先支援的裝置 |
| 3 | 以地圖或搜尋進入的 session：平均檢視幾棵樹、跳出率 | MongoDB | 哪種入口較能引導民眾深入瀏覽 |
| 4 | 最常用的篩選條件、最常被搜尋的樹種 | MongoDB | 改善搜尋介面、調整預設篩選 |
| 5 | **高關注、低認養的郵遞區號** | MongoDB × PostgreSQL | 優先在哪些地區推廣認養 |
| 6 | **熱門但尚未被認養的路樹** | MongoDB × PostgreSQL | 首頁「推薦認養」名單 |

報告建議以第 5 項作為「牽涉 NoSQL 的分析功能」：

- 它用到 `$match`、`$group`、`$addToSet`、`$out` 等聚合階段。
- 它同時結合 PostgreSQL 的認養資料，能直接回答營運問題。

## 執行

以下的 `<MONGO_USER>` / `<MONGO_PASSWORD>` 換成 `.env` 中的值。

1. 執行 MongoDB 的分析，結果會輸出到 `zipcode_interest`、`tree_interest` 兩個集合：

```bash
docker compose exec -T mongo mongosh -u <MONGO_USER> -p <MONGO_PASSWORD> --quiet < docs/nosql/behavior_analysis.js
```

2. 在 PostgreSQL 建立接收結果的資料表（只需一次；每次重新匯入前清空）：

```bash
docker compose exec -T db psql -U trees -d trees -c "CREATE TABLE IF NOT EXISTS mongo_zipcode_interest (zipcode varchar(5) PRIMARY KEY, views int, viewers int)" -c "CREATE TABLE IF NOT EXISTS mongo_tree_interest (tree_id int PRIMARY KEY, zipcode varchar(5), views int, viewers int)" -c "TRUNCATE mongo_zipcode_interest, mongo_tree_interest"
```

3. 把兩個集合匯出成 CSV，直接匯入 PostgreSQL：

```bash
docker compose exec -T mongo mongoexport -u <MONGO_USER> -p <MONGO_PASSWORD> --authenticationDatabase admin --quiet -d trees -c zipcode_interest --type=csv --fields zipcode,views,viewers | docker compose exec -T db psql -U trees -d trees -c "\copy mongo_zipcode_interest FROM PSTDIN WITH (FORMAT csv, HEADER)"
```

```bash
docker compose exec -T mongo mongoexport -u <MONGO_USER> -p <MONGO_PASSWORD> --authenticationDatabase admin --quiet -d trees -c tree_interest --type=csv --fields tree_id,zipcode,views,viewers | docker compose exec -T db psql -U trees -d trees -c "\copy mongo_tree_interest FROM PSTDIN WITH (FORMAT csv, HEADER)"
```

4. 執行合併分析：

```bash
docker compose exec -T db psql -U trees -d trees < docs/sql/analysis_interest_vs_adoption.sql
```

`mongo_*` 兩張表只是分析用的暫存結果，不屬於系統的資料表，也不會被 `generate_data --flush` 清除。

## 效能

聚合查詢的 `$match` 會用到 `generate_data` 建立的索引，例如：

- `event: "tree_view"` 加上時間範圍 → `(event, ts)` 索引。

可用 `explain("executionStats")` 比較有無索引時的 `totalDocsExamined` 與執行時間，作為報告中效能分析的素材：

```js
db.user_events.explain("executionStats").aggregate([
  { $match: { event: "tree_view", ts: { $gte: new Date(Date.now() - 90 * 864e5) } } },
  { $group: { _id: "$tree_id", views: { $sum: 1 } } },
])
```
