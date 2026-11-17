# 路樹維護系統

管理行政區路段上的路樹清冊、巡查紀錄與維護工單（修剪、病蟲害防治、扶正、移除、補植）。

架構沿用 [investment-system](https://github.com/JonnyTang1/investment-system) 與
[bitfinex-margin-funding-bot](https://github.com/JonnyTang1/bitfinex-margin-funding-bot)：
**PostgreSQL + Django REST API + React (Vite) + Nginx**，以 Docker Compose 部署。

## 架構

```
                      ┌─ /             → React SPA（總覽、路樹清冊、路樹詳細 / 巡查、維護工單）
Client ──► nginx :80 ─┼─ /api/ /admin/ → web (Django + DRF + Gunicorn) ──► db (PostgreSQL)
                      └─ /static/      → Django collectstatic
```

| 服務 | 說明 |
|---|---|
| `db` | `postgres:17-alpine`，只綁定 127.0.0.1 |
| `web` | Django API + 管理後台；啟動時自動 migrate / collectstatic / 建立管理員 |
| `nginx` | 建置 React SPA 並反向代理 Django |

## 資料模型（ER）

```
District 行政區 ─1:N─ Road 路段 ─1:N─ Tree 路樹 ─N:1─ Species 樹種
                                         │
                          ┌──────────────┴──────────────┐
                    1:N Inspection 巡查紀錄 ──0..1:N── MaintenanceTask 維護工單
                          │                              │
                     N:1 User 巡查人員              N:1 User 負責人
```

| 資料表 | 重點欄位 | 限制 |
|---|---|---|
| `District` 行政區 | 名稱、代碼 | 名稱、代碼唯一 |
| `Road` 路段 | 行政區、名稱、長度 | 同一行政區內路名唯一 |
| `Species` 樹種 | 中文名、學名、建議修剪週期 | 中文名唯一 |
| `Tree` 路樹 | 樹籍編號、樹種、路段、經緯度、樹高、胸徑、種植日期、健康狀態、存活 / 已移除 | 樹籍編號唯一；health、status 建索引 |
| `Inspection` 巡查紀錄 | 路樹、巡查人員、日期、健康狀態、病蟲害 / 傾斜 / 斷枝 | 日期不可晚於今天 |
| `MaintenanceTask` 維護工單 | 路樹、來源巡查、類型、優先、狀態、負責人、預定 / 完成日期、費用 | 狀態為「已完成」時必須有完成日期（CHECK constraint） |

業務規則：

- 新增巡查時，巡查人員自動填入目前登入者；若為該樹最新一筆巡查，同步更新路樹的健康狀態。
- 工單標記完成且未填完成日期時，自動填入今天；「移除」工單完成後路樹改為「已移除」。
- 刪除行政區 / 路段 / 樹種時，若仍有路樹引用則拒絕（`PROTECT`）。

權限：所有 API 需登入；行政區、路段、樹種只有管理員（staff）可寫入；路樹、巡查、工單登入者可新增 / 修改，刪除限管理員。

## 如何開始

### 1. 準備設定

```bash
cp .env.example .env
```

至少修改 `POSTGRES_PASSWORD`、`DJANGO_SECRET_KEY`，並填入 `DJANGO_SUPERUSER_*` 以自動建立管理員帳號。

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

### 2. 啟動（正式環境）

```bash
docker compose up -d --build
```

開啟 <http://localhost>，以管理員帳號登入。

### 3. 建立示範資料（選用）

```bash
docker compose exec web python manage.py seed_demo
```

會建立 3 個行政區、7 條路段、6 種樹種、60 株路樹，以及對應的巡查紀錄與維護工單。加上 `--reset` 會先清空路樹相關資料。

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

所有端點皆在 `/api/` 下，使用 Django session 登入（SPA 與 API 同網域，不需 CORS）。

| 端點 | 說明 |
|---|---|
| `GET /api/health/` | 健康檢查（含資料庫連線） |
| `GET /api/csrf/` | 設定 CSRF cookie |
| `GET /api/auth/me/`、`POST /api/auth/login/`、`POST /api/auth/logout/` | 登入狀態 |
| `GET /api/trees/dashboard/` | 總覽統計 |
| `GET /api/trees/options/` | 下拉選單選項（健康狀態、工單類型 / 狀態…） |
| `/api/trees/districts/`、`/roads/`、`/species/` | 基本資料 CRUD |
| `/api/trees/trees/?q=&district=&road=&species=&health=&status=` | 路樹 CRUD（分頁 50 筆） |
| `/api/trees/inspections/?tree=&health=` | 巡查紀錄 CRUD |
| `/api/trees/tasks/?tree=&status=&kind=&open=1` | 維護工單 CRUD |

## 目錄結構

```
backend/
  config/           Django 設定、URL
  core/             健康檢查、登入 / 登出 API、管理後台登入導向
  trees/            路樹業務：models、serializers、views、admin、seed_demo、tests
frontend/
  src/api/          API client 與型別
  src/components/   Layout、分頁、狀態標籤
  src/pages/        首頁、登入、trees/（總覽、清冊、詳細、工單）
nginx/              SPA 建置 + 反向代理設定
```
