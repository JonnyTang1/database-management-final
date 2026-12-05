# 路樹維護系統

專案基底：**PostgreSQL + Django REST API + React (Vite) + Nginx**，以 Docker Compose 部署。
架構沿用 [investment-system](https://github.com/JonnyTang1/investment-system) 與
[bitfinex-margin-funding-bot](https://github.com/JonnyTang1/bitfinex-margin-funding-bot)。

目前狀態：

- **資料層**：資料字典中的 18 個資料表（Django models + migrations + 資料後台）
- **後端業務 API**：企畫書 1.1 節的全部功能，端點與格式依 [`docs/frontend-api.md`](docs/frontend-api.md)
- **前端**：三種角色的功能頁面（見下方「前端」），預設直接連接後端
- **NoSQL**：MongoDB 記錄使用者行為（搜尋、地圖瀏覽、檢視路樹），見 `backend/core/behavior.py`
- **模擬資料**：`generate_data` 以 NYC 311 真實案件 + 時間軸模擬產生 15 張資料表與行為紀錄（見下方「產生完整模擬資料」）

前端仍保留內建的 mock API（`VITE_USE_MOCK=1`），可在沒有後端時單獨展示。

## 架構

```
                      ┌─ /             → React SPA
Client ──► nginx :80 ─┼─ /api/ /admin/ → web (Django + DRF + Gunicorn) ─┬─► db (PostgreSQL)：交易資料
                      └─ /static/      → Django collectstatic             └─► mongo (MongoDB)：行為紀錄
```

| 服務 | 說明 |
|---|---|
| `db` | `postgres:17-alpine`，綁定位址由 `POSTGRES_BIND_ADDRESS` 控制（預設範例 `0.0.0.0` 對外開放，見下方「遠端連線資料庫」） |
| `mongo` | `mongo:8`，存放使用者行為紀錄（集合 `user_events`），帳號密碼為 `.env` 的 `MONGO_USER` / `MONGO_PASSWORD` |
| `web` | Django API + 管理後台；啟動時自動 migrate / collectstatic / 建立管理員 |
| `nginx` | 建置 React SPA 並反向代理 Django |

## 如何開始

### 1. 準備設定

```bash
cp .env.example .env
```

至少修改 `POSTGRES_PASSWORD`、`MONGO_PASSWORD`（只用英數字）、`DJANGO_SECRET_KEY`，並填入 `DJANGO_SUPERUSER_EMAIL`、`DJANGO_SUPERUSER_NAME`、`DJANGO_SUPERUSER_PASSWORD` 以自動建立管理員帳號（以 email 登入）。

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

### 2. 啟動（正式環境）

```bash
docker compose up -d --build
```

開啟 <http://localhost>。

### 開發模式

Django runserver 自動重載 + Vite HMR：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

前端：<http://localhost:5173>（Vite 會把 `/api`、`/admin`、`/static`、`/media` 代理到 Django）。

### 產生完整模擬資料（報告與效能測試用）

前提：`zipcode`、`species_trait`、`trees` 已匯入真實資料。以下指令產生其餘 15 張資料表與 MongoDB 行為紀錄，
回報案件與種樹許願使用 NYC 311 的真實案件（產生原則見 [`docs/data_generation.md`](docs/data_generation.md)）：

```bash
docker compose exec web python manage.py fetch_311                                              # 下載 311 路樹案件（2024-01-01 至今）
docker compose exec web python manage.py generate_data --flush --nyc311 data/nyc311_trees.csv   # 產生資料
docker compose exec -T db psql -U trees -d trees < docs/sql/check_generated_data.sql            # 一致性檢查，應全為 0
```

- `--flush` 會清除 15 張表的所有資料（含使用者）與 MongoDB 的 `user_events`，**不會**動到匯入的路樹、郵遞區號、樹種。
- 不加 `--nyc311` 則回報與許願也全部模擬；`--scale 0.2` 可產生較少的資料，`--seed` 固定亂數種子。
- 帳號：`admin@example.com`（管理員）、`maintain@example.com`（維護人員）、`user@example.com`（一般使用者），
  所有帳號密碼皆為 `demo1234`。

### 載入示範資料

> ⚠️ `seed_demo --flush` 會刪除**包含路樹、郵遞區號、樹種在內**的所有資料，改成 25 棵示範路樹；
> 已匯入真實路樹後請改用上面的 `generate_data`。

與前端 mock 模式相同的一組資料（8 位使用者、25 棵路樹，涵蓋全部 18 個資料表），
時間會平移到今天，讓「逾期」、「3 天前提交」等相對關係維持不變：

```bash
docker compose exec web python manage.py seed_demo           # 資料庫沒有路樹時才載入
docker compose exec web python manage.py seed_demo --flush   # 清除所有使用者與業務資料後重新載入
```

| 帳號 | 角色 |
|---|---|
| `ming@example.com` | 一般使用者（有認養樹木、有待辦） |
| `yijun@example.com` | 一般使用者（回報人） |
| `zhihao@example.com` | 維護人員（自行設定範圍） |
| `meiling@example.com` | 維護人員（範圍由管理員指定並鎖定） |
| `admin@example.com` | 管理員 |

密碼皆為 `demo1234`。開發模式（Vite）的登入頁會列出這些帳號，點一下即可登入；正式建置不顯示。

### 執行測試

```bash
docker compose exec web python manage.py test
```

不使用 Docker 時，可用 SQLite 快速跑後端測試：

```bash
cd backend && pip install -r requirements.txt && DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py test
```

## 遠端連線資料庫

`.env` 中 `POSTGRES_BIND_ADDRESS=0.0.0.0` 時，PostgreSQL 會對外開放在 `POSTGRES_EXPOSE_PORT`（預設 5432）：

```bash
psql "postgresql://<POSTGRES_USER>:<POSTGRES_PASSWORD>@<伺服器 IP>:5432/<POSTGRES_DB>"
```

DBeaver / pgAdmin / DataGrip 填入相同的主機、port、資料庫、帳號、密碼即可。

### MongoDB 帳號密碼

`MONGO_USER` / `MONGO_PASSWORD` **只在 mongo 資料卷第一次建立時**用來建立帳號；之後修改 `.env` 不會改變既有帳號，
連線會出現 `Authentication failed`。行為紀錄可隨時用 `generate_data` 重新產生，因此最簡單的作法是刪除資料卷重建：

```bash
docker compose stop mongo web && docker compose rm -f mongo
docker volume rm street-tree-maintenance_mongo_data   # 名稱為 <COMPOSE_PROJECT_NAME>_mongo_data
docker compose up -d                                   # 依目前的 .env 建立帳號，web 也會帶入新的 MONGO_URL
```

密碼請只用英數字（會直接放進連線字串）。

MongoDB（行為紀錄）預設只綁定本機（`MONGO_BIND_ADDRESS=127.0.0.1`）：

```bash
mongosh "mongodb://<MONGO_USER>:<MONGO_PASSWORD>@localhost:27017/trees?authSource=admin"
```

安全注意事項：

- `POSTGRES_PASSWORD` 一定要改成強密碼（對外開放的 5432 會持續被掃描、暴力破解）。
- 在雲端供應商的防火牆（DigitalOcean Cloud Firewall、GCP VPC firewall、Azure NSG 等）只允許自己的 IP 連 5432。**Docker 映射的 port 會繞過主機的 ufw**，只設 ufw 沒有用。
- 不需要遠端連線時，改回 `POSTGRES_BIND_ADDRESS=127.0.0.1` 並執行 `docker compose up -d db`；此時仍可用 SSH tunnel 連線：`ssh -L 5432:127.0.0.1:5432 user@<伺服器 IP>`，再連 `localhost:5432`。
- 修改 `POSTGRES_PASSWORD` 不會影響已初始化的資料庫，需進容器執行 `ALTER USER ... PASSWORD '...'`。

## API

完整規格（請求 / 回應欄位、權限、商業規則）見 [`docs/frontend-api.md`](docs/frontend-api.md)；
前端的 `frontend/src/api/endpoints.ts` 與 `types.ts` 是同一份契約的 TypeScript 版本。

| 前綴 | 程式 | 內容 |
|---|---|---|
| `/api/health/`、`/api/csrf/`、`/api/auth/…` | `core/` | 健康檢查、CSRF、登入 / 登出（Django session） |
| `/api/dashboard/` | `core/dashboard.py` | 首頁統計（依角色） |
| `/api/uploads/` | `core/uploads.py` | 上傳照片，回傳 `photo_url` |
| `/api/auth/register/` | `accounts/user_views.py` | 公開註冊（一般使用者，成功後直接登入） |
| `/api/accounts/…` | `accounts/` | 個人資料與變更密碼（`me/`）、使用者管理（`users/`）、維護人員清單、服務範圍（自行設定 / 管理員指定並鎖定 / 解除鎖定） |
| `/api/trees/…` | `trees/` | 郵遞區號、樹種、路樹查詢與管理（軟刪除 / 還原）、地圖檢索（`map/?bbox=`） |
| `/api/tickets/…` | `tickets/` | 問題回報（具名 / 匿名）、定期維護、審核、分派、維護結果與檢查、結案 |

### 認養（`/api/adoptions/`）

### 認養（`/api/adoptions/`）

| 端點 | 權限 | 說明 |
|---|---|---|
| `GET applications/?mine=true&status=&tree_id=` | 本人 / 管理員 | 認養申請（分頁）；管理員可看全部，附申請人目前認養數、累積積分、違規數、是否曾停權 |
| `POST applications/` `{tree_id}` | 一般使用者 | 提出認養申請；停權者、未開放或已有認養人的樹不可申請 |
| `POST applications/<id>/review/` `{status, review_note}` | 管理員 | 核准或駁回；核准即建立 ADOPTION、關閉該樹開放認養，並自動駁回同一棵樹其他審核中的申請 |
| `GET mine/` | 登入者 | 自己的認養（進行中在前），附積分彙總 |
| `GET ?user_id=&tree_id=&current=true` | 管理員 | 全部認養 |
| `GET <id>/`、`POST <id>/release/` | 本人 / 管理員 | 查詢、自願結束認養（樹重新開放申請） |
| `GET care-logs/?mine=true&status=&application_id=` | 本人 / 管理員 | 維護日誌（分頁） |
| `POST care-logs/` `{application_id, work_date, content, note, photo_urls}` | 認養人 | 提交日誌；日期不可為未來或早於認養開始 |
| `POST care-logs/<id>/review/` `{status, points_earned}` | 管理員 | 審核；駁回時積分一律為 0 |
| `GET violations/?mine=true&user_id=&application_id=`、`POST violations/` | 本人 / 管理員 | 違規紀錄；`ticket_id` 須為該認養路樹的案件 |
| `GET adopters/` | 管理員 | 認養人彙總（違規多、積分低的在前），停權管理用 |
| `GET suspensions/`、`POST suspensions/` `{user_id, reason, application_ids}` | 管理員 | 停權；`application_ids` 空陣列表示終止全部進行中的認養，並駁回其審核中的申請 |
| `POST suspensions/<id>/lift/` `{reason}` | 管理員 | 復權：停權中不得申請認養，復權後恢復申請資格；停權紀錄與已終止的認養保留 |

積分（企畫書假設 A7）不另存，查詢時以子查詢計算：Σ 已核准日誌 `points_earned` − Σ 違規 `points_deducted`。

### 種樹許願（`/api/wishes/`）

| 端點 | 權限 | 說明 |
|---|---|---|
| `GET ?mine=true / ?assigned_to_me=true / &status=` | 本人 / 維護人員 / 管理員 | 許願（分頁）；`zipcode` 由最近的使用中路樹推定 |
| `POST` `{wished_species, address, lat, lng}` | 登入者 | 具名提出許願；座標四捨五入到 6 位小數 |
| `GET map/?bbox=` | 登入者 | 地圖範圍內進行中的許願（不含提出人資料） |
| `GET <id>/` | 提出人 / 負責人員 / 管理員 | 單筆許願 |
| `POST <id>/review/` `{status}` | 管理員 | 核准或駁回 |
| `POST <id>/assign/` `{worker_id}` | 管理員 | 指定種植人員，許願地點須在其服務範圍（WORKER_AREA）內 |
| `POST <id>/plant/` `{tree_id, zipcode, address?, latitude?, longitude?}` | 負責的維護人員 | 回報完成種植：新增 TREES 一筆並標示為 planted |

錯誤一律回傳 `{"detail": "..."}`（400 業務規則、403 未登入或權限不足、404 找不到）或欄位錯誤 `{"欄位": ["..."]}`。

## 前端

### 功能對照（企畫書 1.1 節）

| 角色 | 頁面 | 路徑 | 對應功能 |
|---|---|---|---|
| 所有人 | 路樹查詢 / 詳情 | `/trees`、`/trees/:id` | 依地區、樹種、健康狀態查詢；詳情含案件紀錄與認養歷程；1.1.2-1 新增問題回報（在地圖或詳情頁點「回報問題」開啟對話框，具名 / 匿名、上傳照片；未登入一律匿名） |
| 所有人 | 註冊 | `/register` | 公開註冊一般使用者帳號（維護人員與管理員由管理員建立） |
| 登入者 | 個人資料 | `/profile` | 修改姓名、電子郵件與密碼（點右上角的名字進入） |
| 一般使用者 | 我的案件 | `/my/tickets` | 1.1.2-2 查詢案件處理進度；結案前任何階段都可取消（需填原因，保留取消紀錄） |
| 一般使用者 | 我的認養 | `/my/adoptions` | 1.1.2-3 申請認養、1.1.2-4 提交及查詢維護日誌、積分與違規；停權中會顯示原因與影響，復權後顯示提醒 |
| 一般使用者 | 待辦工作 | `/my/tasks` | 1.1.2-5 處理認養樹木的案件 |
| 一般使用者 | 種樹許願 | `/wishes` | 1.1.2-6 提出及查詢種樹許願 |
| 維護人員 | 維護範圍 | `/worker/area` | 1.1.3-1 設定維護範圍（地圖點選或清單勾選；管理員指定時鎖定） |
| 維護人員 | 待辦工作 | `/my/tasks` | 1.1.3-2 接收及查詢案件、1.1.3-3 回報維護結果、1.1.3-4 執行種植及回報結果（種植工作與案件列在同一清單，舊網址 `/worker/planting` 會導向這裡） |
| 管理員 | 案件管理（左側分類側欄） | `/manage/tickets` 等五個分類 | 以下五類審核集中在同一個版面，左側側欄切換並顯示各類待處理件數（問題案件另標逾期分派）；「管理」選單只放一個「案件管理」入口 |
| 管理員 | 案件審核與分派 | `/manage/tickets` | 1.1.4-1 審核及分派、1.1.4-3 建立定期維護案件；可取消任何尚未結束的案件 |
| 管理員 | 維護結果檢查 | `/manage/results` | 1.1.4-2 檢查案件處理結果（可要求補件） |
| 管理員 | 認養申請審核 | `/manage/adoptions` | 1.1.4-4 審核認養申請（附申請人歷史紀錄） |
| 管理員 | 維護日誌與積分 | `/manage/care-logs` | 1.1.4-5 審核日誌、給分與記錄違規 |
| 管理員 | 停權管理 | `/manage/suspensions` | 1.1.4-7 管理認養停權；可為停權中的使用者復權（需填原因，恢復申請資格，紀錄保留） |
| 管理員 | 種樹許願審核 | `/manage/wishes` | 1.1.4-9 審核及分派種樹許願 |
| 管理員 | 維護人員範圍 | `/manage/workers` | 1.1.4-6 指定維護人員的維護範圍（地圖顯示各區人力，紅框為無人負責） |
| 管理員 | 使用者管理 | `/manage/users`、`/manage/users/new` | 查詢、建立使用者（任何角色）、編輯角色與狀態、停用 / 啟用、重設密碼 |
| 管理員 | 路樹管理 | `/manage/trees` | 1.1.4-8 管理路樹資料（軟刪除） |

### 地圖檢索

以 [Leaflet](https://leafletjs.com/) + OpenStreetMap 圖磚顯示路樹（共用元件在 `frontend/src/components/map/`）：

| 頁面 | 地圖功能 |
|---|---|
| 路樹查詢 `/trees`（認養與回報入口） | 預設為地圖檢視，套用相同篩選；綠 = 開放認養、藍 = 已有認養人；點樹即可申請認養或回報問題（舊網址 `/report` 會導向這裡） |
| 種樹許願 `/wishes` | 點地圖選種植地點（可拖曳），自動帶入座標並反查地址；附近 6 公尺內有路樹或許願時提醒 |
| 路樹管理 `/manage/trees` | 顏色代表健康程度；點樹編輯 / 停用 / 恢復；「在地圖上新增路樹」點選位置後自動帶入座標、郵遞區號與地址；編輯對話框內可拖曳調整位置 |

- 路樹依地圖可視範圍載入（`GET /api/trees/map/?bbox=`），縮放等級 15 以上才載入，單次最多 2000 棵。
- 搜尋框同時搜尋資料庫路樹（編號、地址、樹種）與 OpenStreetMap Nominatim 地點；縮放按鈕下方的 ◎ 可移到目前位置。
- 瀏覽器需能連線 `tile.openstreetmap.org`（底圖）與 `nominatim.openstreetmap.org`（地點搜尋、地址反查）；
  無法連線時路樹標記與資料庫搜尋仍可使用。

> SPA 的管理頁面放在 `/manage/`，不是 `/admin/`：nginx 會把 `/admin/` 全部轉給 Django，
> 該路徑留給 Django 的資料後台。

### 示範資料模式（不需要後端）

`VITE_USE_MOCK=1` 時，所有 `/api/...` 請求由 `frontend/src/api/mock/` 接手，資料與 `seed_demo` 相同，
存在記憶體中、重新整理頁面即還原：

```bash
cd frontend && VITE_USE_MOCK=1 npm run dev
```

預設（`VITE_USE_MOCK=0`）連接 Django 後端，mock 會被切成獨立 chunk 而不會載入。

### 前後端介面契約

- [`docs/frontend-api.md`](docs/frontend-api.md)：所有端點的路徑、請求 / 回應格式與商業規則
- `frontend/src/api/types.ts`：資料字典對應的 TypeScript 型別
- `frontend/src/api/endpoints.ts`：端點與方法一覽
- `frontend/src/api/mock/server.ts`：與後端相同的行為，供沒有後端時展示

## 目錄結構

```
backend/
  config/           Django 設定、URL
  core/             健康檢查、登入 / 登出、儀表板、照片上傳、共用 API 工具（api.py）、seed_demo
  accounts/         USERS（自訂使用者模型，以 email 登入）、WORKER、WORKER_AREA
  trees/            ZIPCODE、SPECIES_TRAIT、TREES
  tickets/          ISSUE_TICKET、TICKET_PHOTO、ASSIGNMENT、MAINT_RESULT、RESULT_PHOTO
  adoptions/        ADOPTION_APPLICATION、SUSPENSION、ADOPTION、CARE_LOG、LOG_PHOTO、VIOLATION
  wishes/           WISH_REQUEST
frontend/
  src/api/          API client、型別、端點定義
  src/api/mock/     內建 mock API 與種子資料（VITE_USE_MOCK=1 時啟用）
  src/components/   Layout、共用 UI 元件、路樹搜尋下拉
  src/lib/          日期格式化、useAsync / useAction 等 hooks
  src/pages/        各角色的功能頁面
  src/auth.tsx      登入狀態、RequireAuth（含角色檢查）
  src/index.css     設計系統（設計代幣、元件樣式、深色模式、響應式）
docs/               企畫書、資料字典、前端 API 規格
nginx/              SPA 建置 + 反向代理設定
```

## 新增功能

1. 後端：`python manage.py startapp <app>`，加入 `config/settings.py` 的 `INSTALLED_APPS`，並在 `config/urls.py` 掛上 `path("api/<app>/", include("<app>.urls"))`。
2. 前端：在 `src/api/types.ts` 補型別、`src/api/endpoints.ts` 補端點，於 `src/pages/` 新增頁面，在 `src/App.tsx` 加路由（需登入的頁面以 `RequireAuth` 包起來，限定角色再加 `roles`），並在 `src/components/Layout.tsx` 的 `MAIN_ITEMS` 或 `MENUS` 加選單。
