# 資料建置方式

本文件說明資料庫中各資料表的資料來源與產生原則，對應期末報告 4.2.3「資料建置方式」。

## 1. 總覽

| 類別 | 資料表 | 來源 |
|---|---|---|
| 真實資料 | `zipcode`、`species_trait`、`trees` | NYC 2015 Street Tree Census 等公開資料（另行匯入） |
| 真實資料 + 模擬補足 | `issue_ticket`（一般回報）、`wish_request` | NYC 311 Service Requests 的路樹案件；處理流程為模擬 |
| 模擬資料 | 其餘 13 張資料表 | `generate_data` 以時間軸模擬產生 |
| 模擬資料（NoSQL） | MongoDB `user_events` | `generate_data` 產生，系統上線後由 API 即時寫入 |

原則：

1. **能取得真實資料的部分一律使用真實資料**：路樹、郵遞區號、樹種，以及民眾回報與種樹申請
   （311 的案件類型、時間、地點、結案時間都是真實的）。
2. **無法取得的部分（使用者、認養、維護日誌、分派、處理結果等）以模擬產生**，但不是各表獨立亂數，
   而是**依時間先後模擬每一個事件**（申請 → 審核 → 認養 → 日誌 → 違規 → 停權……），
   讓狀態機、時間先後、角色限制與系統的業務規則（`*/services.py`）自然成立。
3. 機率分布參考現實情況設定（長尾分布、季節性、上班時間、行政區差異），讓分析查詢能得到有意義的結果。
4. **可重現**：同一個 `--seed` 會產生完全相同的資料；`docs/sql/check_generated_data.sql` 驗證 17 項業務規則。

## 2. 產生步驟

```bash
# 1. 下載 NYC 311 路樹案件（需能連到 data.cityofnewyork.us）
docker compose exec web python manage.py fetch_311 --start 2024-01-01
# 2. 產生 15 張資料表與 MongoDB 行為紀錄（約數分鐘，依路樹數量而定）
docker compose exec web python manage.py generate_data --flush --nyc311 data/nyc311_trees.csv
# 3. 驗證一致性（每一項都應為 0）
docker compose exec -T db psql -U trees -d trees < docs/sql/check_generated_data.sql
```

| 參數 | 說明 |
|---|---|
| `--nyc311 CSV` | 使用 311 真實案件；不提供時一般回報與許願也改為模擬 |
| `--start` | 模擬起始日，預設 2024-01-01，結束於執行當下 |
| `--scale` | 資料量倍率（使用者數、模擬案件數、行為紀錄數），預設 1.0；311 案件在 `scale < 1` 時隨機抽樣 |
| `--seed` | 亂數種子，預設 42 |
| `--sessions` | 背景瀏覽 session 數，預設 150,000 × scale |
| `--flush` | 清除 15 張表、MongoDB `user_events`，以及先前許願種植新增的路樹；不影響匯入的路樹 |

所有帳號的密碼皆為 `demo1234`；示範帳號為 `admin@example.com`（管理員）、`maintain@example.com`（維護人員）、
`user@example.com`（一般使用者，有認養與日誌）。

各資料表筆數可用以下 SQL 查詢（報告中的筆數表請以實際執行結果為準）：

```sql
SELECT 'users' AS table_name, count(*) FROM users
UNION ALL SELECT 'worker', count(*) FROM worker
UNION ALL SELECT 'worker_area', count(*) FROM worker_area
UNION ALL SELECT 'zipcode', count(*) FROM zipcode
UNION ALL SELECT 'species_trait', count(*) FROM species_trait
UNION ALL SELECT 'trees', count(*) FROM trees
UNION ALL SELECT 'issue_ticket', count(*) FROM issue_ticket
UNION ALL SELECT 'ticket_photo', count(*) FROM ticket_photo
UNION ALL SELECT 'assignment', count(*) FROM assignment
UNION ALL SELECT 'maint_result', count(*) FROM maint_result
UNION ALL SELECT 'result_photo', count(*) FROM result_photo
UNION ALL SELECT 'adoption_application', count(*) FROM adoption_application
UNION ALL SELECT 'adoption', count(*) FROM adoption
UNION ALL SELECT 'care_log', count(*) FROM care_log
UNION ALL SELECT 'log_photo', count(*) FROM log_photo
UNION ALL SELECT 'violation', count(*) FROM violation
UNION ALL SELECT 'suspension', count(*) FROM suspension
UNION ALL SELECT 'wish_request', count(*) FROM wish_request;
```

MongoDB：`db.user_events.aggregate([{$group: {_id: "$event", n: {$sum: 1}}}])`。

## 3. 311 真實案件的處理

資料集：NYC Open Data「311 Service Requests」（`erm2-nwe9`），條件為公園處（DPR）受理的路樹相關案件。

**對應到路樹**：311 只有座標，沒有路樹編號；以空間格網索引找出 **60 公尺內最近的使用中路樹**，
找不到的案件捨棄（執行時會列出對應與捨棄的筆數）。

**對應到問題類型**（`core/datagen/nyc311.py`）：

| 311 complaint_type | descriptor 關鍵字 | issue_type |
|---|---|---|
| New Tree Request | — | 轉為 `wish_request` |
| （任何類型） | insect / disease / pest | 病蟲害 |
| Dead/Dying Tree | — | 樹木枯死 |
| Uprooted Stump | — | 樹樁殘留 |
| Root/Sewer/Sidewalk Condition | — | 根部隆起 |
| Illegal Tree Damage | — | 人為破壞 |
| Overgrown Tree/Branches | sign / light / traffic | 枝條遮蔽號誌 |
| Overgrown Tree/Branches | wire / line | 枝條碰觸電線 |
| Overgrown Tree/Branches | 其他 | 枝條過長 |
| Damaged Tree | lean / uproot / fallen tree | 樹木傾倒 |
| Damaged Tree | 其他 | 枝條斷裂 |

**沿用的真實資訊**：提出時間（含季節、暴風雨日的尖峰）、地點、案件類型；
`closed_date` 用來推估處理完成時間；`resolution_description` 含「查無問題、不需處理、私人土地、重複」
等字眼的案件由管理員**不受理**。許願則依 resolution 判斷核准或駁回。

**時區**：311 的時間沒有時區，一律視為系統時區（`settings.TIME_ZONE`）的當地時間，以保留一天中的時段分布。

**模擬補足**：311 沒有「樹穴環境髒亂」等本系統特有的類型，以模擬補充；回報人（311 不公開）
由模擬使用者擔任，約 25% 為匿名回報。

## 4. 各資料表的產生方式

### 4.1 使用者（`users`、`worker`、`worker_area`）

- **一般使用者**：20,000 × scale 人，姓名以 Faker（zh_TW）產生。每人住在某棵路樹附近（決定他常回報、
  常瀏覽的郵遞區號）。回報頻率與瀏覽頻率為 **Pareto 長尾分布**：少數熱心民眾貢獻大部分回報。
  12% 是認養人，分為三種照護習慣：認真（35%，平均每 10 天一筆日誌）、一般（45%，24 天）、
  虎頭蛇尾（20%，數個月後停止）。
- **維護人員**：每個行政區依郵遞區號數與路樹數配置（約每 3.5 個郵遞區號或每 8,000 棵樹一人，取多者），每個郵遞區號由兩位人員負責；
  65% 為正式人員、35% 為額外聘請；40% 的服務範圍由管理員指定（`area_source = admin`）。
  每位人員有自己的工作效率與補件機率。
- **管理員**：8 人，各自的工作量不同。
- **last_login** 由該使用者最後一次活動推算；長期未使用且沒有進行中業務的少數帳號為停用。

### 4.2 認養（`adoption_application`、`adoption`、`care_log`、`log_photo`、`violation`、`suspension`）

以事件佇列依時間處理：

| 事件 | 規則 |
|---|---|
| 申請 | 認養人在住家 300 公尺內（找不到再擴大）挑選存活、開放認養、目前沒有認養人的路樹；第一次申請的時間越接近現在越多（系統逐漸成長），之後約每 90 天可能再申請一棵 |
| 審核 | 上班時間處理，中位數約 1.5 天；核准率 86%；核准時同一棵樹其他審核中的申請自動駁回（與 `review_application` 相同） |
| 維護日誌 | 依照護習慣的間隔提交，冬季間隔 ×1.8、夏季 ×0.8；75% 附 1–3 張照片；93% 審核通過，積分 5–15 分，駁回為 0 分 |
| 逾期違規 | 超過 45 天沒有日誌記一次違規（10 → 15 → 20 分）；約 35% 被記違規後恢復照護，部分人主動結束認養 |
| 停權 | 累計扣分達 40 分停權：所有進行中的認養以 `suspended` 結束、審核中的申請自動駁回（與 `suspend_adopter` 相同） |
| 復權 | 35% 的停權在 2–8 個月後復權，其中部分人再次申請 |
| 自願結束 | 18% 的認養在 3–23 個月後自願結束，路樹重新開放認養 |

此外，認養中的路樹被回報「樹穴環境髒亂」或「樹木枯死」時，約 25% 會記錄與該案件連結的違規。

### 4.3 案件（`issue_ticket`、`ticket_photo`、`assignment`、`maint_result`、`result_photo`）

案件來源有三種，合併後依提出時間處理：

1. **311 真實回報**（見第 3 節）。
2. **模擬回報**：每種問題類型有每棵樹每天被回報的機率；健康不佳、枯死、受電線影響的樹較容易被回報。
   枝條斷裂與樹木傾倒集中在夏秋與每年約 6 個暴風雨日；病蟲害與枯死集中在 5–9 月。
3. **定期維護**：管理員每月為各行政區約 0.25% 的路樹排定維護（每年約 3%），只挑選當時沒有認養人的路樹
   （與 `create_scheduled` 相同）；枯死、樹樁、受電線影響、健康不佳的樹優先，並依樹況決定類型。

處理流程：

| 階段 | 規則 |
|---|---|
| 受理 | 上班時間審核，中位數約 20 小時。與同一棵樹處理中的同類案件重複時多半不受理；另有約 5% 不受理、2% 由回報人在審核前取消 |
| 分派 | 受理後約半天內分派。小問題且該樹有認養人時，60% 交由認養人處理；否則從負責該郵遞區號的兩位人員中挑**手上案件較少者** |
| 期限 | 依急迫度：樹木傾倒 2 天、枝條斷裂 3 天、電線 7 天……根部隆起 30 天、定期維護 30–60 天 |
| 完成時間 | 對數常態分布，與急迫度、**人員效率、行政區係數（Bronx、Queens 較慢）、人員當下的工作量**（最多慢一倍）成正比；311 案件以真實結案時間推估 |
| 改派 | 逾期 7 天以上的案件約 35% 改派給另一位人員 |
| 檢查 | 依人員的補件率（4–20%）要求補件，補件後重新上傳；通過後於數小時內結案 |
| 取消 | 受理後約 1.5% 被取消（回報人自行處理、併案等） |

模擬結束時仍在進行中的案件，會停在當下應有的狀態（待審核、已分派未回報、待檢查等），
讓管理員與維護人員的待辦頁面都有資料。

### 4.4 種樹許願（`wish_request`）

- 來源為 311 New Tree Request（真實地址與座標）；沒有 311 資料時在既有路樹 15–40 公尺處模擬，春秋兩季較多。
- 樹種依現有路樹的樹種比例挑選，35% 選擇適合種在電線下的樹種。
- 約一週後審核（核准約 55%），核准後指定負責該區的維護人員。
- 種植於 NYC 植樹季（春季 3/15–5/31、秋季 10–11 月），80% 完成種植並**新增一棵路樹**（與 `plant_wish` 相同）。

### 4.5 照片

所有照片欄位指向 `media/uploads/samples/` 的 8 張示意圖（SVG），只用來展示，不是真實照片。

## 5. 行為紀錄（MongoDB `user_events`）

行為紀錄是只增不改、欄位因事件而異的大量事件流，不需要 JOIN 與交易控制，因此存在 MongoDB。
文件格式見 `backend/core/behavior.py`。系統上線後，路樹列表搜尋、地圖瀏覽與路樹詳情 API 會即時寫入
（`source: "live"`）；`generate_data` 產生的歷史紀錄為 `source: "generated"`：

1. **與關聯式資料一致的行為**：70% 的具名回報在提出前 1–30 分鐘檢視該路樹；
   申請認養前一週內檢視該樹 1–4 次，半數先搜尋可認養的樹；40% 的日誌提交前檢視自己的樹；
   許願前瀏覽地圖。
2. **背景瀏覽**：150,000 × scale 個 session，55% 為登入的一般使用者（瀏覽頻率長尾分布，多半看自己住的區），
   其餘為未登入訪客。每個 session 以地圖或搜尋開始，接著檢視 0–7 棵樹。
   各郵遞區號的熱門程度 = 路樹數 × 關注度係數（對數常態）；每日數量隨時間成長 2.5 倍，
   週末 ×1.25、春夏 ×1.3、冬季 ×0.8；62% 來自手機。

建立的索引：`ts`、`(event, ts)`、`tree_id`、`(user_id, ts)`、`(zipcode, event)`。

## 6. 一致性驗證

`docs/sql/check_generated_data.sql` 檢查 17 項規則，例如：審核者都是管理員、處理人員是負責該郵遞區號的維護人員
或當時的認養人、已結案的案件最新結果為通過、同一棵樹的認養期間不重疊、停權期間沒有新的申請、
定期維護只排給沒有認養人的樹等。每一項的違規筆數都應為 0。
