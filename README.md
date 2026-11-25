# 路樹維護系統

專案基底：**PostgreSQL + Django REST API + React (Vite) + Nginx**，以 Docker Compose 部署。
架構沿用 [investment-system](https://github.com/JonnyTang1/investment-system) 與
[bitfinex-margin-funding-bot](https://github.com/JonnyTang1/bitfinex-margin-funding-bot)。

目前包含共用骨架（登入、健康檢查、版面）與資料字典中的 18 個資料表（Django models + migrations + 管理後台），業務 API 與頁面待後續加入。

## 架構

```
                      ┌─ /             → React SPA
Client ──► nginx :80 ─┼─ /api/ /admin/ → web (Django + DRF + Gunicorn) ──► db (PostgreSQL)
                      └─ /static/      → Django collectstatic
```

| 服務 | 說明 |
|---|---|
| `db` | `postgres:17-alpine`，只綁定 127.0.0.1 |
| `web` | Django API + 管理後台；啟動時自動 migrate / collectstatic / 建立管理員 |
| `nginx` | 建置 React SPA 並反向代理 Django |

## 如何開始

### 1. 準備設定

```bash
cp .env.example .env
```

至少修改 `POSTGRES_PASSWORD`、`DJANGO_SECRET_KEY`，並填入 `DJANGO_SUPERUSER_EMAIL`、`DJANGO_SUPERUSER_NAME`、`DJANGO_SUPERUSER_PASSWORD` 以自動建立管理員帳號（以 email 登入）。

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

前端：<http://localhost:5173>（Vite 會把 `/api`、`/admin`、`/static` 代理到 Django）。

### 執行測試

```bash
docker compose exec web python manage.py test
```

不使用 Docker 時，可用 SQLite 快速跑後端測試：

```bash
cd backend && pip install -r requirements.txt && DJANGO_USE_SQLITE=1 DJANGO_DEBUG=1 python manage.py test
```

## API

| 端點 | 說明 |
|---|---|
| `GET /api/health/` | 健康檢查（含資料庫連線） |
| `GET /api/csrf/` | 設定 CSRF cookie |
| `GET /api/auth/me/`、`POST /api/auth/login/ {email, password}`、`POST /api/auth/logout/` | 登入狀態（Django session） |
| `/api/tickets/…`、`/api/assignments/…`、`/api/results/…` | 問題回報、案件分派、維護結果（測試清單見 [docs/tickets_api.md](docs/tickets_api.md)） |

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

積分（企畫書假設 A7）不另存，查詢時以子查詢計算：Σ 已核准日誌 `points_earned` − Σ 違規 `points_deducted`。

### 種樹許願（`/api/wishes/`）

| 端點 | 權限 | 說明 |
|---|---|---|
| `GET ?mine=true / ?assigned_to_me=true / &status=` | 本人 / 維護人員 / 管理員 | 許願（分頁）；`zipcode` 由最近的使用中路樹推定 |
| `POST` `{wished_species, address, lat, lng}` | 登入者 | 具名提出許願；座標四捨五入到 6 位小數 |
| `GET <id>/` | 提出人 / 負責人員 / 管理員 | 單筆許願 |
| `POST <id>/review/` `{status}` | 管理員 | 核准或駁回 |
| `POST <id>/assign/` `{worker_id}` | 管理員 | 指定種植人員，許願地點須在其服務範圍（WORKER_AREA）內 |
| `POST <id>/plant/` `{tree_id, zipcode, address?, latitude?, longitude?}` | 負責的維護人員 | 回報完成種植：新增 TREES 一筆並標示為 planted |

錯誤一律回傳 `{"detail": "..."}`（400 業務規則、403 權限、404 找不到）或欄位錯誤 `{"欄位": ["..."]}`。

## 目錄結構

```
backend/
  config/           Django 設定、URL
  core/             健康檢查、登入 / 登出 API、管理後台登入導向
  accounts/         USERS（自訂使用者模型，以 email 登入）、WORKER、WORKER_AREA
  trees/            ZIPCODE、SPECIES_TRAIT、TREES
  tickets/          ISSUE_TICKET、TICKET_PHOTO、ASSIGNMENT、MAINT_RESULT、RESULT_PHOTO
  adoptions/        ADOPTION_APPLICATION、SUSPENSION、ADOPTION、CARE_LOG、LOG_PHOTO、VIOLATION
  wishes/           WISH_REQUEST
frontend/
  src/api/          API client（fetch + CSRF）
  src/components/   Layout、ErrorBoundary
  src/pages/        首頁、登入、404
  src/auth.tsx      登入狀態、RequireAuth
nginx/              SPA 建置 + 反向代理設定
```

## 新增功能

1. 後端：`python manage.py startapp <app>`，加入 `config/settings.py` 的 `INSTALLED_APPS`，並在 `config/urls.py` 掛上 `path("api/<app>/", include("<app>.urls"))`。
2. 前端：在 `src/pages/` 新增頁面，於 `src/App.tsx` 加路由（需登入的頁面以 `RequireAuth` 包起來），並在 `src/components/Layout.tsx` 的 `NAV_ITEMS` 加選單。
