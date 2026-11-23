# 問題案件 / 分派 / 維護結果 API 測試清單

範圍：`ISSUE_TICKET`、`TICKET_PHOTO`、`ASSIGNMENT`、`MAINT_RESULT`、`RESULT_PHOTO`（程式在 `backend/tickets/`）。

## 0. 測試前準備

```bash
cd backend
DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py migrate
DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py seed_ticket_demo
DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py runserver 8000
```

（用 Docker 開發模式則改成 `docker compose exec web python manage.py seed_ticket_demo`。）

`seed_ticket_demo` 會建立以下測試資料（密碼皆為 `demo12345`，可重複執行）：

| user_id | 帳號 | 角色 | 說明 |
|---|---|---|---|
| 1 | admin@demo.test | admin | 管理員 |
| 2 | worker@demo.test | worker | 維護人員，服務範圍 10001 |
| 3 | user@demo.test | general | 一般使用者（回報人） |
| 4 | adopter@demo.test | general | 路樹 900001 的認養人 |

路樹：`900001`（有認養人）、`900002`；兩棵都在郵遞區號 `10001`。
（若資料庫原本就有使用者，user_id 會不同，以指令印出的為準。）

### 登入方式（Session + CSRF）

最簡單：DEBUG 模式下用瀏覽器開 `http://localhost:8000/api/...`（DRF 網頁介面），先登入即可直接送出表單。

用 curl：

```bash
B=http://localhost:8000
curl -s -c admin.jar $B/api/csrf/ > /dev/null
curl -s -b admin.jar -c admin.jar -H "X-CSRFToken: $(awk '/csrftoken/{print $7}' admin.jar)" \
  -H 'Content-Type: application/json' -d '{"email":"admin@demo.test","password":"demo12345"}' $B/api/auth/login/
```

之後每個 POST 都要帶 `-b admin.jar -H "X-CSRFToken: $(awk '/csrftoken/{print $7}' admin.jar)"`。
其他帳號把 `admin` 換成 `worker` / `user` / `adopter`。沒帶 CSRF token 會得到 `403 {"detail":"CSRF Failed: CSRF token missing."}`。

### 共通欄位說明

- `progress`（處理進度，由狀態推導）：`pending_review` 待審核 → `awaiting_assignment` 待分派 → `in_progress` 處理中 → `result_submitted` 待檢查 →（`need_more` 需補件）→ `result_approved` 待結案 → `completed` 已完成；不受理為 `rejected`。
- 時間格式為 ISO 8601（台北時區，如 `2026-11-23T15:04:23.638189+08:00`）。
- 權限不足：`403 {"detail": "..."}`；未登入存取需登入的 API 也是 `403`；不存在：`404 {"detail": "No ... matches the given query."}`；驗證錯誤：`400 {"欄位名": ["錯誤訊息"]}` 或 `400 {"detail": "..."}`。

---

## 一般使用者

### 1. 新增問題回報 `POST /api/tickets/`

- 權限：任何人（未登入一律為匿名回報）
- 格式：`multipart/form-data`（要上傳圖片時）或 JSON
- 欄位：`tree_id`（必填）、`issue_type`（必填，≤30 字）、`description`、`is_anonymous`（true/false，預設 false）、`photos`（檔案，可多個，最多 10 張，jpg/jpeg/png/gif/webp，每張 ≤10MB）

```bash
curl -s -b user.jar -H "X-CSRFToken: $(awk '/csrftoken/{print $7}' user.jar)" \
  -F tree_id=900001 -F issue_type=枝條斷裂 -F description=樹枝垂到人行道 -F photos=@tree.jpg \
  $B/api/tickets/
```

預期 `201`：

```json
{
  "ticket_id": 1,
  "tree": {"tree_id": 900001, "spc_common": null, "zipcode": "10001", "address": "100 W 30th St",
           "latitude": "40.748800", "longitude": "-73.991900", "is_active": true},
  "ticket_type": "report", "issue_type": "枝條斷裂", "description": "樹枝垂到人行道",
  "is_anonymous": false, "created_at": "2026-11-23T15:04:23.638189+08:00",
  "status": "submitted", "accepted_at": null, "resolved_at": null,
  "progress": "pending_review", "progress_label": "待管理員審核",
  "photos": ["/media/tickets/1/5774c25d....jpg"],
  "results": []
}
```

匿名（未登入，或帶 `is_anonymous=true`）預期 `201`：

```json
{"ticket_id": 2, "is_anonymous": true, "created_at": "...", "photos": [],
 "detail": "匿名回報已送出；匿名案件無法查詢後續進度"}
```

錯誤情境：
- `tree_id=999`（不存在）→ `400 {"tree_id": ["路樹不存在"]}`
- 已軟刪除的路樹 → `400 {"tree_id": ["此路樹已移除，無法回報"]}`
- 上傳 `.exe` → `400 {"photos": "不支援的檔案格式：..."}`
- 缺 `issue_type` → `400 {"issue_type": ["此為必需欄位。"]}`

回傳的 `photos` 網址可直接打開：`GET http://localhost:8000/media/tickets/1/xxxx.jpg` → `200`。

### 2. 查詢自己的案件 `GET /api/tickets/mine/`

- 權限：已登入；只列出自己**具名**回報的案件（匿名的不會出現）
- 篩選：`?status=submitted|accepted|rejected`

預期 `200`：上面第 1 項格式的陣列。`results` 只含**管理員已檢查通過**的維護結果（不含審核意見）：

```json
[{"ticket_id": 1, ..., "progress": "completed", "progress_label": "已完成",
  "resolved_at": "2026-11-23T15:04:23.794061+08:00",
  "results": [{"result_id": 1, "work_date": "2026-11-23", "content": "已修剪", "note": null,
               "submitted_at": "...", "photos": ["/media/results/1/xxxx.jpg"]}]}]
```

### 3. 查詢單一案件 `GET /api/tickets/<ticket_id>/`

- 權限：管理員、案件的處理人員、具名回報人；其他人 → `403 {"detail": "無權查看此案件"}`
- 回傳內容依身分不同：
  - 回報人：同第 2 項單筆格式（無 `reporter`、無分派細節）
  - 處理人員：第 2 項欄位（`results` 除外）+ `accepted_by` + `assignments`（見第 6 項）
  - 管理員：處理人員的內容 + `reporter`（`{"user_id", "name", "role"}`，匿名 / 定期維護為 `null`）

---

## 管理員

### 4. 列出所有案件 `GET /api/tickets/`

- 權限：管理員（其他人 `403 {"detail": "僅限管理員操作"}`）
- 篩選（皆可選、可組合）：`status`、`ticket_type=report|scheduled`、`tree_id`、`zipcode`、`issue_type`（部分比對）、`resolved=true|false`、`progress=<上面的進度代碼>`
- 例：`GET /api/tickets/?progress=pending_review`、`GET /api/tickets/?ticket_type=scheduled&resolved=false`

預期 `200`：案件陣列，欄位同第 1 項 + `reporter`、`accepted_by`（不含 `results` / `assignments`），依提出時間新到舊。

### 5. 審核（受理 / 不受理）回報 `POST /api/tickets/<ticket_id>/review/`

```json
{"decision": "accept"}      // 或 "reject"
```

預期 `200`：管理員版完整案件，`status` 變 `accepted`（或 `rejected`），`accepted_by` 為自己、`accepted_at` 有值，`progress` 為 `awaiting_assignment`（或 `rejected`）、`assignments: []`。

錯誤：案件不是 `submitted` → `400 {"detail": "案件目前狀態為 accepted，只能審核 submitted 的案件"}`

### 6. 建立定期維護案件 `POST /api/tickets/scheduled/`

```json
{"tree_ids": [900001, 900002], "issue_type": "定期維護", "description": "年度修剪"}
```

`issue_type` 預設「定期維護」；重複的 tree_id 只建一筆。

預期 `201`：每棵樹一筆案件的陣列，`ticket_type: "scheduled"`、`reporter: null`、`is_anonymous: false`、`status: "accepted"`（直接受理）、`progress: "awaiting_assignment"`。

錯誤：`{"tree_ids": [900001, 99]}` → `400 {"tree_ids": ["路樹不存在：[99]"]}`（整批都不會建立）。

### 7. 查詢可分派人員 `GET /api/tickets/<ticket_id>/candidates/`

預期 `200`（認養人列在前面，供優先分派）：

```json
{
  "ticket_id": 1, "tree_id": 900001, "zipcode": "10001",
  "adopters": [{"user_id": 4, "name": "示範認養人", "role": "general", "open_assignments": 0}],
  "workers":  [{"user_id": 2, "name": "示範維護人員", "role": "worker", "open_assignments": 0,
                "employment_type": "staff", "area_source": "self"}]
}
```

`workers` 是服務範圍（WORKER_AREA）涵蓋該樹郵遞區號的維護人員；`open_assignments` 是此人目前手上未結案的案件數。

### 8. 分派 / 重新分派 `POST /api/tickets/<ticket_id>/assignments/`

```json
{"assignee_id": 2, "due_date": "2026-12-31"}
```

預期 `201`：管理員版完整案件，`progress: "in_progress"`，`assignments` 多一筆：

```json
"assignments": [{
  "assignment_id": 1, "ticket_id": 1,
  "assignee": {"user_id": 2, "name": "示範維護人員", "role": "worker"},
  "assigned_by": {"user_id": 1, "name": "示範管理員", "role": "admin"},
  "assigned_at": "...", "due_date": "2026-12-31", "results": []
}]
```

再分派一次就是改派：新的那筆成為有效分派，舊處理人員不能再回報結果。

錯誤：
- 案件還沒受理 → `400 {"detail": "案件須先受理（accepted）才能分派"}`
- 已結案 → `400 {"detail": "案件已結案，無法再分派"}`
- 指派給一般使用者（且不是這棵樹的認養人），例如 `assignee_id: 3` → `400 {"assignee_id": "處理人員須為維護人員，或該路樹目前的認養人"}`
- `due_date` 早於今天 → `400 {"due_date": ["完成期限不可早於今天"]}`

### 9. 列出維護結果 `GET /api/results/`

- 篩選：`status=pending|approved|need_more`、`ticket_id`、`assignee_id`
- 例：`GET /api/results/?status=pending`（待檢查清單）

預期 `200`：

```json
[{"ticket_id": 1, "tree_id": 900001, "issue_type": "枝條斷裂",
  "assignee": {"user_id": 2, "name": "示範維護人員", "role": "worker"}, "due_date": "2026-12-31",
  "result_id": 1, "assignment_id": 1, "work_date": "2026-11-23", "content": "已修剪", "note": null,
  "submitted_at": "...", "status": "pending", "reviewed_by": null, "reviewed_at": null,
  "review_comment": null, "photos": ["/media/results/1/xxxx.jpg"]}]
```

### 10. 檢查維護結果 `POST /api/results/<result_id>/review/`

```json
{"status": "approved"}
{"status": "need_more", "review_comment": "請補上修剪後的照片"}
```

預期 `200`：第 9 項單筆格式，`status` 已更新、`reviewed_by` 為自己、`reviewed_at` 有值。
要求補件後案件 `progress` 為 `need_more`，處理人員可再上傳一筆結果。

錯誤：
- `need_more` 沒填意見 → `400 {"review_comment": ["要求補件時須填寫檢查意見"]}`
- 已檢查過 → `400 {"detail": "此結果已檢查過"}`

### 11. 確認結案 `POST /api/tickets/<ticket_id>/resolve/`

不需 body。條件：最新一次分派的最新一筆結果為 `approved`。

預期 `200`：管理員版完整案件，`resolved_at` 有值，`progress: "completed"`。

錯誤：
- 結果未通過 / 沒有結果 → `400 {"detail": "最新一次分派的維護結果尚未檢查通過，無法結案"}`
- 已結案 → `400 {"detail": "案件已結案"}`

---

## 維護人員 / 認養人（處理人員）

### 12. 我的分派 `GET /api/assignments/mine/`

- `?active=true`：只列出還要處理的（案件未結案且是最新分派）；`?active=false`：歷史 / 已被改派的

預期 `200`：

```json
[{"assignment_id": 1,
  "ticket": {"ticket_id": 1, "tree": {...}, "ticket_type": "report", "issue_type": "枝條斷裂",
             "description": "樹枝垂到人行道", "is_anonymous": false, "created_at": "...",
             "status": "accepted", "accepted_by": {...}, "accepted_at": "...", "resolved_at": null,
             "progress": "in_progress", "progress_label": "處理中",
             "photos": ["/media/tickets/1/xxxx.jpg"]},
  "assigned_by": {"user_id": 1, "name": "示範管理員", "role": "admin"},
  "assigned_at": "...", "due_date": "2026-12-31", "is_current": true, "results": []}]
```

### 13. 單一分派 `GET /api/assignments/<assignment_id>/`

- 權限：該處理人員或管理員；其他人 → `403 {"detail": "無權查看此分派"}`
- 預期 `200`：第 12 項單筆格式

### 14. 回報維護結果 `POST /api/assignments/<assignment_id>/results/`

- 格式：`multipart/form-data`（或 JSON 不附圖）
- 欄位：`work_date`（必填，YYYY-MM-DD）、`content`（必填）、`note`、`photos`（檔案，可多個）

```bash
curl -s -b worker.jar -H "X-CSRFToken: $(awk '/csrftoken/{print $7}' worker.jar)" \
  -F work_date=2026-11-23 -F content=已修剪斷枝 -F photos=@after.jpg \
  $B/api/assignments/1/results/
```

預期 `201`：

```json
{"result_id": 1, "assignment_id": 1, "work_date": "2026-11-23", "content": "已修剪斷枝", "note": null,
 "submitted_at": "...", "status": "pending", "reviewed_by": null, "reviewed_at": null,
 "review_comment": null, "photos": ["/media/results/1/xxxx.jpg"]}
```

錯誤：
- 不是被分派的人 → `403 {"detail": "只有被分派的處理人員可以回報結果"}`
- 已有待檢查的結果 → `400 {"detail": "已有待檢查的結果，請等待管理員檢查後再補件"}`
- 已被改派 → `400 {"detail": "此案件已重新分派給其他人員，本分派不能再回報結果"}`
- 案件已結案 → `400 {"detail": "案件已結案或非處理中，無法回報結果"}`
- `work_date` 晚於今天 → `400 {"work_date": ["維護日期不可晚於今天"]}`；早於分派日 → `400 {"work_date": "維護日期不可早於分派日期"}`

### 15. 單一維護結果 `GET /api/results/<result_id>/`

- 權限：管理員或該結果的處理人員
- 預期 `200`：第 9 項單筆格式

---

## 其他

### 16. 進度代碼對照 `GET /api/tickets/progress-choices/`

不需登入。預期 `200`：

```json
{"pending_review": "待管理員審核", "rejected": "不受理", "awaiting_assignment": "已受理，待分派",
 "in_progress": "處理中", "result_submitted": "已回報結果，待檢查", "need_more": "需補件",
 "result_approved": "結果已通過，待確認結案", "completed": "已完成"}
```

---

## 建議測試順序（完整流程）

1. `user` 登入 → #1 回報路樹 900001（附圖）→ 得到 `ticket_id = 1`
2. `admin` 登入 → #4 `?progress=pending_review` 看得到 → #5 受理
3. #7 查候選人（應看到認養人 4、維護人員 2）→ #8 分派給 `assignee_id: 2`
4. `worker` 登入 → #12 `?active=true` 看到案件 → #14 回報結果
5. `admin` → #9 `?status=pending` → #10 `need_more`（填意見）→ `user` 用 #3 看，`results` 仍為空
6. `worker` → #14 再補件 → `admin` → #10 `approved` → #11 結案
7. `user` → #2 看到 `progress: "completed"` 與通過的結果與圖片
8. 權限：`user` 打 #4 → 403；`adopter` 打 #3 → 403；`worker` 打 #6 → 403

自動化測試：`cd backend && DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py test tickets`
