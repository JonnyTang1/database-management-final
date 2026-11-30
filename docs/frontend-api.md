# 前後端 API 規格

本文件是前端（`frontend/`）與 Django 後端（`backend/`）之間的介面契約，下列端點後端皆已實作。
前端預設連接後端；設 `VITE_USE_MOCK=1` 時改由內建的 mock API 提供相同行為，可在沒有後端時展示。

- 型別定義（請求 / 回應欄位）：`frontend/src/api/types.ts`
- 端點對照（路徑與方法）：`frontend/src/api/endpoints.ts`
- 行為參考（權限、狀態轉換、衍生欄位計算）：`frontend/src/api/mock/server.ts`
- 測試資料：`frontend/src/api/mock/data.ts`；後端以 `python manage.py seed_demo` 載入同一份資料
  （`backend/core/fixtures/demo_data.json`），`backend/core/tests_api.py` 以此確認儀表板數字與 mock 一致

### 整合時統一的規則

四個開發分支合併時，以下行為在各分支間原本不一致，統一如下（mock 也已同步）：

| 項目 | 統一後的規則 |
|---|---|
| 路徑前綴 | 每個 app 掛在自己的前綴下：`/api/accounts/`、`/api/trees/`、`/api/tickets/`（含 `assignments/`、`results/`）、`/api/adoptions/`、`/api/wishes/` |
| 照片 | 先 `POST /api/uploads/` 取得 `photo_url`，表單再以 `photo_urls` 陣列送出（JSON），不在各表單內直接 multipart 上傳 |
| 回報問題 | 不需登入；未登入者的回報一律匿名（`reporter_id` 為 NULL），登入者可選 `anonymous: true`。照片上傳同樣開放（未登入僅限 tickets 類別） |
| 路樹查詢 | `GET /api/trees/…`（含郵遞區號、樹種、詳情）公開唯讀，供未登入者選擇回報的路樹；詳情中只有管理員與回報人本人看得到回報人；停用路樹與寫入仍限管理員 |
| 申請認養 | 僅限 `role = general`（企畫書 1.1.2-3）；其他角色回 403，前端只對一般使用者顯示「申請認養」 |
| 分派處理人員 | 維護人員的服務範圍須涵蓋該樹郵遞區號（企畫書 1.1.3-1），或為該樹目前的認養人；否則 400 |
| 結案 | 最新一次分派的最新維護結果須為 `approved` |
| 路樹軟刪除 | 同時結束進行中的認養（`end_reason = tree_removed`）、駁回審核中的申請、關閉開放認養 |
| 路樹編輯 | PATCH 可整筆送回 `Tree`，唯讀 / 衍生欄位（`is_active`、`borough`…）一律忽略；`tree_id` 不可修改 |
| 未登入 | Django session 驗證下回 403（前端不依賴 401 與 403 的差別） |

---

## 0. 全域約定

| 項目 | 約定 |
|---|---|
| 路徑前綴 | 全部掛在 `/api/` 之下 |
| 驗證 | 沿用現有的 Django session（`/api/auth/login/`），不需要 JWT |
| CSRF | 非安全方法帶 `X-CSRFToken`，前端已處理 |
| 日期時間 | `DATETIME` 回傳 ISO 8601 字串；`DATE` 回傳 `YYYY-MM-DD` |
| 小數 | `latitude` / `longitude` / `mature_height` 以 **數字** 回傳，請設定 `REST_FRAMEWORK = {"COERCE_DECIMAL_TO_STRING": False}` |
| 分頁 | DRF `PageNumberPagination`：`{count, next, previous, results}`，查詢參數 `page`、`page_size` |
| 錯誤 | 非 2xx 時回 `{"detail": "中文錯誤訊息"}`；前端會直接顯示這段文字給使用者 |
| 權限 | 未登入或角色不符 403、找不到資料 404、驗證失敗 400 |

### 顯示用欄位

為了避免前端為了顯示一個名字而多打一次 API，列表端點請一併回傳 JOIN 後的欄位。
命名慣例是在外鍵欄位後面加上 `_name` / `_address` 等，例如：

```jsonc
{
  "ticket_id": 1001,
  "tree_id": 180683,
  "tree_address": "108 WEST 104 STREET",   // JOIN TREES
  "tree_zipcode": "10025",
  "tree_borough": "Manhattan",             // JOIN ZIPCODE
  "reporter_id": 1,
  "reporter_name": "王小明",                // JOIN USERS
  "photos": ["uploads/tickets/1001-a.jpg"] // TICKET_PHOTO 展開成陣列
}
```

多值屬性（`TICKET_PHOTO` / `RESULT_PHOTO` / `LOG_PHOTO` / `WORKER_AREA`）一律展開成字串陣列。

---

## 1. 已存在的端點

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/health/` | 健康檢查 |
| GET | `/api/csrf/` | 設定 CSRF cookie |
| GET | `/api/auth/me/` | 目前登入者，未登入回 `{"user": null}` |
| POST | `/api/auth/login/` | `{email, password}` |
| POST | `/api/auth/logout/` | — |
| POST | `/api/auth/register/` | 公開註冊 `{name, email, password}`：只能建立 `role = 'general'`，成功回 201 `{user}` 並直接登入；需 CSRF，同一 IP 每小時 20 次（`DJANGO_REGISTER_RATE`），已登入時回 400 |

`/api/auth/me/` 的 `user` 需要多回兩個欄位供前端使用：`account_status`、`last_login`。

---

## 2. 儀表板

### `GET /api/dashboard/`

一次回傳首頁要用的統計，依角色決定哪些區塊有值（不適用的回 `null`）。

```jsonc
{
  "general": {
    "my_tickets": 3, "my_open_tickets": 1, "my_adoptions": 2,
    "my_pending_logs": 1, "my_tasks": 1, "my_wishes": 2, "net_points": 45
  },
  "worker": {
    "open_tasks": 3, "overdue_tasks": 1, "need_more_results": 1,
    "planting_tasks": 1, "area_count": 2, "area_source": "self"
  },
  "admin": {
    "pending_tickets": 3, "unassigned_tickets": 1, "pending_results": 1,
    "pending_applications": 3, "pending_logs": 2, "pending_wishes": 2,
    "overdue_assignments": 2, "active_adoptions": 3, "active_trees": 24
  }
}
```

`general` 對所有登入者都回傳（維護人員與管理員同樣可以回報、認養）。

---

## 3. 主檔

| 方法 | 路徑 | 回應 |
|---|---|---|
| GET | `/api/trees/zipcodes/` | `Zipcode[]`，含 `tree_count`（該區有效路樹數） |
| GET | `/api/trees/zipcodes/?geo=true` | 另附 `center_lat`、`center_lng`：資料庫沒有郵遞區號邊界，以該區使用中路樹座標的平均值當中心，供地圖選取維護範圍；沒有路樹時為 `null` |
| GET | `/api/trees/species/` | `SpeciesTrait[]` |

---

## 4. 路樹 TREES

### `GET /api/trees/`

查詢參數：`search`（比對 `tree_id` / `address` / `spc_common` / `zipcode`）、`zipcode`、`borough`、
`spc_common`、`status`、`health`、`adoption_open`、`adoptable`、`is_active`、`page`、`page_size`。

- `is_active` 預設 `true`；傳 `false` 只看已軟刪除的，傳 `all` 看全部（僅管理員需要）
- `bbox=south,west,north,east`：只回傳此經緯度範圍內的路樹（與 `/api/trees/map/` 相同）
- `adoptable=true`：`adoption_open = TRUE` **且** `status = 'Alive'` **且** 沒有進行中的認養

每筆 `Tree` 除了資料表欄位外，另需計算：

| 欄位 | 計算方式 |
|---|---|
| `borough` | JOIN `ZIPCODE` |
| `is_adopted` | 存在 `ADOPTION.released_at IS NULL` 且其申請指向本樹 |
| `adopter_name` | 上述認養對應的 `USERS.name`，否則 `null` |
| `open_ticket_count` | `ISSUE_TICKET` 中 `status <> 'rejected'` 且 `resolved_at IS NULL` 的筆數 |

### `GET /api/trees/map/`（地圖檢索）

地圖依可視範圍載入路樹用，**不分頁**。查詢參數與 `GET /api/trees/` 相同（`page`、`page_size` 除外），另加：

- `bbox=south,west,north,east`（緯度, 經度, 緯度, 經度）：只回傳範圍內的路樹；格式錯誤或超出範圍回 400
- `limit`：最多回傳幾棵，預設 1000、上限 3000

回應 `{count, truncated, results: MapTree[]}`：`truncated = true` 表示範圍內的路樹超過 `limit`（前端提示使用者放大地圖）。
`MapTree` 為 `Tree` 的精簡版：`tree_id`、`latitude`、`longitude`（數字）、`spc_common`、`address`、`zipcode`、
`status`、`health`、`adoption_open`、`is_active`、`is_adopted`、`open_ticket_count`。

### `GET /api/trees/<tree_id>/`

在 `Tree` 之上再加：`species`（`SpeciesTrait` 或 `null`）、`tickets`（該樹所有案件，新到舊，含 `assignments` 與 `results`）、`adoptions`（歷次認養，新到舊）。

### 管理員專用

| 方法 | 路徑 | 說明 |
|---|---|---|
| POST | `/api/trees/` | 新增；`tree_id` 由使用者輸入（沿用原始資料集編號，不自動遞增），重複須回 400 |
| PATCH | `/api/trees/<id>/` | 編輯 |
| DELETE | `/api/trees/<id>/` | **軟刪除**：`is_active = FALSE`、`removed_at = now()`、`adoption_open = FALSE`；若有進行中的認養，一併設 `released_at` 與 `end_reason = 'tree_removed'` |
| POST | `/api/trees/<id>/restore/` | 取消停用 |

---

## 5. 問題案件 ISSUE_TICKET

### `GET /api/tickets/`

查詢參數：`mine`、`status`、`ticket_type`、`stage`、`tree_id`、`search`、`page`、`page_size`。

- 非管理員只能帶 `mine=true`（只回 `reporter_id = 本人` 的案件），否則回 403
- `stage` 是給管理員的流程篩選：
  - `pending`：`status = 'submitted'`
  - `unassigned`：`status = 'accepted'` 且沒有任何 `ASSIGNMENT` 且 `resolved_at IS NULL`
  - `in_progress`：`status = 'accepted'` 且有 `ASSIGNMENT` 且 `resolved_at IS NULL`
  - `resolved`：`resolved_at IS NOT NULL`
  - `cancelled`：`status = 'cancelled'`

### `POST /api/tickets/`

```jsonc
{ "tree_id": 180683, "issue_type": "枝條斷裂", "description": "…",
  "photo_urls": ["uploads/tickets/a.jpg"], "anonymous": false }
```

`anonymous = true` 時 **`reporter_id` 存 `NULL`**（企畫書：匿名回報無法查詢進度）。
`ticket_type` 固定 `report`、`status` 固定 `submitted`。

每筆 `Ticket` 另有取消紀錄 `cancelled_by`、`cancelled_by_name`、`cancelled_at`、`cancel_reason`（未取消時為 `null`；
回報人自行取消時，對回報人與管理員以外的人隱藏取消者），以及 `can_cancel`：目前登入者是否可以取消，前端據此顯示「取消案件」按鈕。

### 其他

| 方法 | 路徑 | Body | 說明 |
|---|---|---|---|
| GET | `/api/tickets/<id>/` | — | 回報人、處理人員或管理員才能看 |
| POST | `/api/tickets/scheduled/` | `{tree_id, issue_type, description}` | 管理員建立定期維護：`ticket_type='scheduled'`、`reporter_id=NULL`、直接 `status='accepted'`。有認養人的樹應回 400 |
| POST | `/api/tickets/<id>/review/` | `{action: "accept" \| "reject"}` | 設定 `status`、`accepted_by`、`accepted_at`；已審核過回 400 |
| POST | `/api/tickets/<id>/assign/` | `{assignee_id, due_date}` | 新增一筆 `ASSIGNMENT`；同一案件可多次分派 |
| POST | `/api/tickets/<id>/cancel/` | `{reason}` | **取消案件**：回報人（自己具名的回報）或管理員（任何案件，含定期維護與匿名回報）在結案前任何階段都可取消；設 `status = 'cancelled'` 並記錄 `cancelled_by`、`cancelled_at`、`cancel_reason`。已結案、不受理、已取消回 400，其他人回 403。分派與維護結果保留；處理人員的待辦移到「已完成」並標示 `cancelled`，待檢查的結果不再列入檢查（`GET results/?status=pending` 排除、審核回 400） |
| POST | `/api/tickets/<id>/resolve/` | — | 設 `resolved_at`；**沒有任何 `status='approved'` 的維護結果時回 400** |
| GET | `/api/tickets/<id>/assignable/` | — | `{adopter: UserBrief \| null, workers: Worker[]}`；`adopter` 為該樹目前認養人，`workers` 只列服務範圍涵蓋該樹 `zipcode` 的人員 |

---

## 6. 分派與維護結果 ASSIGNMENT / MAINT_RESULT

### `GET /api/tickets/assignments/mine/?done=<bool>`

處理人員（維護人員或認養人皆可）的待辦清單，回 `AssignmentTask[]`（不分頁）。

- `latest_status`：該分派最新一筆 `MAINT_RESULT.status`，沒有則 `null`
- `resolved`：對應案件的 `resolved_at IS NOT NULL`
- `done=false`（預設）回「未完成」：`resolved = false` 且 `latest_status` 不是 `approved`
  （所以 `need_more` 會重新回到待辦清單）
- 依 `due_date` 由近到遠排序

### `POST /api/tickets/assignments/<id>/results/`

```jsonc
{ "work_date": "2026-11-20", "content": "…", "note": "", "photo_urls": [] }
```

只有 `assignee_id = 本人` 可呼叫。新增 `MAINT_RESULT`（`status='pending'`、`reviewed_at=NULL`）與 `RESULT_PHOTO`，回傳更新後的 `AssignmentTask`。

### `GET /api/tickets/results/?status=`（管理員）

回 `MaintResultReviewItem`（`MaintResult` + `ticket_id` / `issue_type` / `tree_id` / `tree_address` / `assignee_name` / `due_date`）。

### `POST /api/tickets/results/<id>/review/`（管理員）

```jsonc
{ "status": "approved" | "need_more", "review_comment": "…" }
```

`need_more` 時 `review_comment` 必填，否則 400。同時寫入 `reviewed_by`、`reviewed_at`。

---

## 7. 認養申請 ADOPTION_APPLICATION

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/adoptions/applications/?mine=&status=` | 非管理員必須帶 `mine=true` |
| POST | `/api/adoptions/applications/` | `{tree_id}` |
| POST | `/api/adoptions/applications/<id>/review/` | `{status: "approved"\|"rejected", review_note}` |

**申請時的檢核**（任一不符回 400）：申請人有停權紀錄、樹木不存在或已停用、`adoption_open = FALSE`、已有進行中的認養、同一人對同一棵樹已有 `submitted` 的申請。

**核准時**：寫入 `reviewed_by` / `reviewed_at` / `review_note`，並**建立一筆 `ADOPTION`**（`application_id` 為主鍵、`adopted_at = now()`）。核准前要再檢查一次樹木是否已被他人認養。

列表每筆另外附上申請人的歷史紀錄，供管理員評估：
`applicant_current_adoptions`、`applicant_total_points`、`applicant_violation_count`、`applicant_suspended`。

---

## 8. 認養關係 ADOPTION

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/adoptions/mine/` | 本人的所有認養，進行中的排前面 |
| GET | `/api/adoptions/?user_id=&current=` | 管理員用 |
| POST | `/api/adoptions/<application_id>/release/` | 自願結束：`released_at = now()`、`end_reason = 'voluntary'` |

每筆 `Adoption` 需附上彙總欄位（企畫書假設 A7：累積積分為衍生資料，不另存）：

| 欄位 | 計算方式 |
|---|---|
| `points_earned` | `SUM(CARE_LOG.points_earned)`，只算 `status = 'approved'` |
| `points_deducted` | `SUM(VIOLATION.points_deducted)` |
| `net_points` | `points_earned - points_deducted` |
| `log_count` / `violation_count` | 筆數 |
| `last_log_date` | `MAX(CARE_LOG.work_date)`，只算已核准 |

---

## 9. 維護日誌 CARE_LOG

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/adoptions/care-logs/?mine=&status=&application_id=` | 非管理員必須帶 `mine=true` |
| POST | `/api/adoptions/care-logs/` | `{application_id, work_date, content, note, photo_urls}` |
| POST | `/api/adoptions/care-logs/<id>/review/` | `{status: "approved"\|"rejected", points_earned}` |

- 提交檢核：只能為自己的認養提交、認養已結束回 400、`work_date` 不可是未來日期
- 審核：`status = 'rejected'` 時 **`points_earned` 強制為 0**（企畫書 2.4.2）；`points_earned` 必須是 ≥ 0 的整數

---

## 10. 違規與停權 VIOLATION / SUSPENSION

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/adoptions/violations/?mine=&user_id=` | 非管理員必須帶 `mine=true` |
| POST | `/api/adoptions/violations/` | `{application_id, ticket_id, reason, points_deducted}`；`points_deducted > 0`，`ticket_id` 可為 `null` |
| GET | `/api/adoptions/adopters/` | 管理員：以認養人為單位的彙總 `AdopterSummary[]`，依違規次數排序；`suspended` 為目前停權中、`suspension_count` 為歷來停權次數（含已復權） |
| GET | `/api/adoptions/suspensions/?user_id=&active=` | `Suspension[]`，含 `terminated_applications`（本次停權終止的 `application_id` 陣列）與復權紀錄 `is_active`、`lifted_at`、`lifted_by`、`lifted_by_name`、`lift_reason`；`active=true` 只看停權中、`false` 只看已復權 |
| POST | `/api/adoptions/suspensions/` | `{user_id, reason, application_ids}` |
| GET | `/api/adoptions/suspensions/mine/` | 登入者：自己的 `Suspension[]`（含已復權），最新在前；「我的認養」據此顯示停權狀態 |
| POST | `/api/adoptions/suspensions/<id>/lift/` | **復權** `{reason}`（管理員）：記錄 `lifted_at`、`lifted_by`、`lift_reason`；已復權回 400 |

**停權的處理**（一筆 `SUSPENSION` 可終止多筆認養）：

1. 建立 `SUSPENSION`
2. 對每筆指定的認養（`application_ids` 為空時代表該使用者名下全部進行中的認養）設
   `released_at = now()`、`end_reason = 'suspended'`、`suspension_id = 新建立的編號`
3. 對應的路樹重新開放申請（`adoption_open = TRUE`）
4. 不刪除任何歷史資料

**停權中**指有尚未復權（`lifted_at IS NULL`）的 `SUSPENSION`：停權中不得提出新申請、也不能被核准。
**復權**只恢復申請資格：停權時終止的認養、自動駁回的申請都不會恢復，停權與復權紀錄都保留；
審核申請時以 `applicant_suspended`（目前停權中）與 `applicant_suspension_count`（歷來停權次數）提供參考。
復權後若再次違規，可以再建立新的停權。

---

## 11. 種樹許願 WISH_REQUEST

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/wishes/?mine=&status=&assigned_to_me=` | 非管理員必須帶 `mine=true` 或 `assigned_to_me=true` |
| POST | `/api/wishes/` | `{wished_species, address, lat, lng}`；一律具名，`requester_id` 為登入者 |
| GET | `/api/wishes/map/?bbox=` | 登入者；地圖範圍內進行中（`submitted` / `approved`）的許願 `MapWish[]`：`{wish_id, wished_species, lat, lng, status, mine}`，**不含提出人資料**，供提出許願時避開重複地點 |
| POST | `/api/wishes/<id>/review/` | `{status: "approved"\|"rejected"}`（管理員） |
| POST | `/api/wishes/<id>/assign/` | `{worker_id}`（管理員，僅 `approved` 可指定） |
| POST | `/api/wishes/<id>/plant/` | `{tree_id, zipcode, address, latitude, longitude}`（維護人員） |

`plant` 的處理：建立一棵新的 `TREES`（`spc_common` 取自 `wished_species`、`status='Alive'`、`adoption_open=TRUE`），
把 `new_tree_id` 寫回許願並將 `status` 改為 `planted`。`tree_id` 重複須回 400。

`Wish` 另外回一個 `zipcode` 欄位：由 `lat`/`lng` 判定的郵遞區號，供管理員依服務範圍指定人員。
mock 以「最近的一棵既有路樹」近似，後端可改用實際的 GIS 查詢或郵遞區號邊界資料。

---

## 12. 維護人員與服務範圍 WORKER / WORKER_AREA

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/accounts/workers/?zipcode=` | 管理員：`Worker[]` |
| GET | `/api/accounts/me/area/` | 維護人員讀自己的資料 |
| PUT | `/api/accounts/me/area/` | `{zipcodes: []}`；**`area_source = 'admin'` 時回 403** |
| PUT | `/api/accounts/workers/<id>/area/` | 管理員指定；同時把 `area_source` 設為 `'admin'`、寫入 `area_set_by` / `area_set_at` |
| POST | `/api/accounts/workers/<id>/area/unlock/` | 改回 `area_source = 'self'`、`area_set_by = NULL` |

`Worker` 的 `zipcodes` 是 `WORKER_AREA` 展開的陣列；
`open_assignments` 是「尚未通過檢查的分派數」（案件未結案，且最新維護結果不存在或為 `need_more`），供分派時參考負載。

更新範圍的做法是整批覆寫：刪掉該人員的 `WORKER_AREA` 再插入新的；空陣列回 400。

---

### 個人資料與使用者管理 USERS

email 一律轉小寫，比對重複時不分大小寫；密碼依 Django 的 `AUTH_PASSWORD_VALIDATORS` 檢查
（至少 8 字元、不可全為數字、不可過於常見或與姓名 / email 太相似），錯誤放在對應欄位，例如 `{"password": ["..."]}`。

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/accounts/me/` | 登入者：`{user}`（與 `/api/auth/me/` 相同） |
| PATCH | `/api/accounts/me/` | 登入者：`{name?, email?}`；其他欄位（如 `role`）回 400 |
| POST | `/api/accounts/me/password/` | 登入者：`{current_password, new_password}`；目前密碼錯誤回 400 `{current_password}`；成功後其他裝置的 session 失效、目前的保留 |
| GET | `/api/accounts/users/?search=&role=&account_status=&page=&page_size=` | 管理員：`Page<ManagedUser>`，`search` 比對姓名、email、編號 |
| POST | `/api/accounts/users/` | 管理員：`{name, email, role, account_status, employment_type?, password}`；`role = 'worker'` 時 `employment_type` 必填，並同時建立 `WORKER`（`area_source = 'self'`） |
| GET | `/api/accounts/users/<id>/` | 管理員：`ManagedUser` |
| PATCH | `/api/accounts/users/<id>/` | 管理員：可改 `name`、`email`、`role`、`account_status`、`employment_type`；不可改密碼 |
| POST | `/api/accounts/users/<id>/password/` | 管理員重設密碼 `{new_password}`（不需舊密碼） |

`ManagedUser`：`{user_id, name, email, role, account_status, last_login, employment_type}`，`employment_type` 只有維護人員有值。

商業規則（違反時回 400 `{detail}`）：

- 帳號**不提供刪除**（回報、認養、分派等紀錄都參照 `USERS`），不再使用時改為 `account_status = 'disabled'`；停用後無法登入，既有的 session 也會失效
- 管理員不能變更自己的角色，也不能停用自己，避免系統沒有可用的管理員
- 已有 `WORKER` 資料的帳號不能改成其他角色（服務範圍與分派紀錄依附在上面）；改成維護人員時建立 `WORKER`

## 13. 照片上傳

```
POST /api/uploads/   (multipart/form-data, fields: file, category = tickets | results | logs)
→ 200 {"photo_url": "/media/uploads/tickets/2026/11/<uuid>.jpg"}
```

接受 jpg / jpeg / png / gif / webp，單檔上限 10 MB。前端的 `PhotoInput` 選檔後立即上傳，
再把回傳的 `photo_url` 放進表單的 `photo_urls`；`PhotoGrid` 對 `/media/` 開頭的路徑直接顯示縮圖。
正式環境由 nginx 的 `/media/` 提供檔案，開發模式由 Django（DEBUG）與 Vite 代理提供。

## 14. 驗證方式

```bash
cd backend && DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py test
```

各 app 的 `tests*.py` 涵蓋本文件的權限與狀態轉換；`core/tests_api.py` 載入 `seed_demo` 後，
比對儀表板數字與前端 mock 對同一份資料計算出的結果。
